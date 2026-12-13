import json
import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse
from starlette.concurrency import run_in_threadpool

from app.errors import RepoLensError
from app.services.citations import validate_citations
from app.services.conversation_store import ConversationStore
from app.services.llm_client import OllamaLLMClient
from app.services.rag_pipeline import (
    INSUFFICIENT_EVIDENCE_ANSWER,
    NO_CONTEXT_ANSWER,
    RagPipeline,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Chat & LLM"])


class ChatRequest(BaseModel):
    repo_id: str = Field(..., min_length=1)
    query: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = Field(default=None, max_length=128)
    history: Optional[List[Dict[str, str]]] = Field(default=None, max_length=20)
    top_k: Optional[int] = Field(default=None, ge=1, le=20)
    token_budget: Optional[int] = Field(default=None, ge=100, le=16000)
    use_graph: bool = True
    graph_hop_depth: int = Field(default=2, ge=1, le=3)


def get_rag_pipeline() -> RagPipeline:
    """Factory function for dependency injection and easy test overriding."""
    return RagPipeline()


conversation_store = ConversationStore()


def prepare_conversation(
    request: ChatRequest,
    pipeline: RagPipeline,
) -> tuple[str, List[Dict[str, str]], str]:
    """Create/load a repository-scoped conversation and condensed query."""
    conversation_id = conversation_store.ensure_conversation(
        request.conversation_id,
        request.repo_id,
    )
    supplied_history = request.history or []
    history = conversation_store.seed_history(
        conversation_id,
        request.repo_id,
        supplied_history,
    )
    condensed_query = pipeline.condense_query(
        request.query,
        request.repo_id,
        history,
    )
    return conversation_id, history, condensed_query


@router.get("/llm/status")
def llm_status() -> Dict[str, Any]:
    """Check whether Ollama is reachable and the configured model is ready."""
    return OllamaLLMClient().status(force=True)


@router.post("/chat")
def chat(request: ChatRequest) -> Dict[str, Any]:
    """Run the RAG pipeline and return a complete answer with citations."""
    pipeline = get_rag_pipeline()
    conversation_id, history, condensed_query = prepare_conversation(
        request,
        pipeline,
    )
    result = pipeline.answer(
        query=request.query,
        repo_id=request.repo_id,
        top_k=request.top_k,
        token_budget=request.token_budget,
        use_graph=request.use_graph,
        graph_hop_depth=request.graph_hop_depth,
        history=history,
        condensed_query=condensed_query,
    )
    conversation_store.add_turn(
        conversation_id,
        request.repo_id,
        request.query,
        result["answer"],
    )
    result["conversation_id"] = conversation_id
    return result


@router.post("/chat/stream")
async def chat_stream(request: ChatRequest) -> EventSourceResponse:
    """Stream a RAG answer via Server-Sent Events (SSE)."""
    pipeline = get_rag_pipeline()

    async def event_generator():
        try:
            # Conversation setup may synchronously call Ollama to condense a
            # follow-up. Keep it off the ASGI event loop as well as retrieval.
            conversation_id, history, condensed_query = await run_in_threadpool(
                prepare_conversation,
                request,
                pipeline,
            )
        except ValueError as exc:
            yield {
                "event": "error",
                "data": json.dumps({"error": str(exc), "status_code": 400}),
            }
            return

        try:
            # FTS construction, embeddings, reranking, and graph traversal are
            # synchronous CPU/model work. Running them inline stalls every
            # other request handled by this async SSE endpoint.
            prepared = await run_in_threadpool(
                pipeline.prepare,
                query=request.query,
                repo_id=request.repo_id,
                top_k=request.top_k,
                token_budget=request.token_budget,
                use_graph=request.use_graph,
                graph_hop_depth=request.graph_hop_depth,
                history=history,
                condensed_query=condensed_query,
            )
        except RepoLensError as exc:
            yield {
                "event": "error",
                "data": json.dumps({"error": exc.message, "status_code": exc.status_code}),
            }
            return
        except Exception as exc:
            logger.exception("Unexpected retrieval failure during SSE chat")
            yield {
                "event": "error",
                "data": json.dumps({"error": str(exc), "status_code": 500}),
            }
            return

        citations = prepared.get("citations") or []
        budget = prepared.get("budget") or {}

        yield {
            "event": "metadata",
            "data": json.dumps(
                {
                    "repo_id": request.repo_id,
                    "query": request.query,
                    "conversation_id": conversation_id,
                    "condensed_query": condensed_query,
                    "citations": citations,
                    "budget": budget,
                }
            ),
        }

        if not prepared.get("context"):
            yield {"event": "token", "data": json.dumps({"token": NO_CONTEXT_ANSWER})}
            try:
                conversation_store.add_turn(
                    conversation_id,
                    request.repo_id,
                    request.query,
                    NO_CONTEXT_ANSWER,
                )
            except Exception as exc:
                logger.exception("Failed to persist completed SSE chat answer")
                yield {
                    "event": "error",
                    "data": json.dumps({"error": str(exc), "status_code": 500}),
                }
                return
            yield {
                "event": "done",
                "data": json.dumps(
                    {
                        "answer": NO_CONTEXT_ANSWER,
                        "conversation_id": conversation_id,
                        "query": request.query,
                        "condensed_query": condensed_query,
                        "citations": citations,
                        "validation": validate_citations(NO_CONTEXT_ANSWER, citations),
                        "budget": budget,
                    }
                ),
            }
            return

        parts = []
        try:
            async for token in pipeline.stream_tokens(prepared):
                parts.append(token)
                yield {"event": "token", "data": json.dumps({"token": token})}
        except RepoLensError as exc:
            yield {
                "event": "error",
                "data": json.dumps({"error": exc.message, "status_code": exc.status_code}),
            }
            return
        except Exception as exc:
            logger.exception("Unexpected LLM streaming error")
            yield {
                "event": "error",
                "data": json.dumps({"error": str(exc), "status_code": 500}),
            }
            return

        full_answer = "".join(parts)
        if full_answer == INSUFFICIENT_EVIDENCE_ANSWER:
            citations = []
            validation = validate_citations(full_answer, [], repo_id=request.repo_id)
        else:
            validation = validate_citations(
                full_answer,
                citations,
                evidence_chunks=prepared.get("selected_chunks") or [],
                repo_id=request.repo_id,
            )
        try:
            conversation_store.add_turn(
                conversation_id,
                request.repo_id,
                request.query,
                full_answer,
            )
        except Exception as exc:
            logger.exception("Failed to persist completed SSE chat answer")
            yield {
                "event": "error",
                "data": json.dumps({"error": str(exc), "status_code": 500}),
            }
            return
        yield {
            "event": "done",
            "data": json.dumps(
                {
                    "answer": full_answer,
                    "conversation_id": conversation_id,
                    "query": request.query,
                    "condensed_query": condensed_query,
                    "citations": citations,
                    "validation": validation,
                    "budget": budget,
                }
            ),
        }

    return EventSourceResponse(event_generator())
