import json
import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from app.errors import RepoLensError
from app.services.citations import validate_citations
from app.services.llm_client import OllamaLLMClient
from app.services.rag_pipeline import NO_CONTEXT_ANSWER, RagPipeline

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Chat & LLM"])


class ChatRequest(BaseModel):
    repo_id: str = Field(..., min_length=1)
    query: str = Field(..., min_length=1)
    top_k: Optional[int] = Field(default=None, ge=1, le=20)
    token_budget: Optional[int] = Field(default=None, ge=100, le=16000)
    use_graph: bool = True


def get_rag_pipeline() -> RagPipeline:
    """Factory function for dependency injection and easy test overriding."""
    return RagPipeline()


@router.get("/llm/status")
def llm_status() -> Dict[str, Any]:
    """Check whether Ollama is reachable and the configured model is ready."""
    return OllamaLLMClient().status(force=True)


@router.post("/chat")
def chat(request: ChatRequest) -> Dict[str, Any]:
    """Run the RAG pipeline and return a complete answer with citations."""
    pipeline = get_rag_pipeline()
    return pipeline.answer(
        query=request.query,
        repo_id=request.repo_id,
        top_k=request.top_k,
        token_budget=request.token_budget,
        use_graph=request.use_graph,
    )


@router.post("/chat/stream")
async def chat_stream(request: ChatRequest) -> EventSourceResponse:
    """Stream a RAG answer via Server-Sent Events (SSE)."""
    pipeline = get_rag_pipeline()

    async def event_generator():
        try:
            prepared = pipeline.prepare(
                query=request.query,
                repo_id=request.repo_id,
                top_k=request.top_k,
                token_budget=request.token_budget,
                use_graph=request.use_graph,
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
                    "citations": citations,
                    "budget": budget,
                }
            ),
        }

        if not prepared.get("context"):
            yield {"event": "token", "data": json.dumps({"token": NO_CONTEXT_ANSWER})}
            yield {
                "event": "done",
                "data": json.dumps(
                    {
                        "answer": NO_CONTEXT_ANSWER,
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
        yield {
            "event": "done",
            "data": json.dumps(
                {
                    "answer": full_answer,
                    "citations": citations,
                    "validation": validate_citations(full_answer, citations),
                    "budget": budget,
                }
            ),
        }

    return EventSourceResponse(event_generator())
