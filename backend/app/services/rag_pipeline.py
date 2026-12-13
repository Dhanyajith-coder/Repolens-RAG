"""Retrieval, prompt assembly, and Ollama generation for repository questions."""

import logging
from typing import Any, Callable, Dict, List, Optional

from langchain_core.messages import BaseMessage

from app.config import settings
from app.errors import RepositoryNotFoundError
from app.retrieval.data_loader import list_repositories, load_mock_data
from app.services.citations import validate_citations
from app.services.context_builder import build_context_with_metadata
from app.services.llm_client import OllamaLLMClient
from app.services.prompts import (
    build_chat_messages,
    build_citation_retry_messages,
    build_condensation_messages,
)

SearchFn = Callable[..., List[Dict[str, Any]]]
RerankFn = Callable[..., List[Dict[str, Any]]]

NO_CONTEXT_ANSWER = (
    "No relevant code was found in this repository for that question. "
    "Try naming a file, function, or behavior that exists in the index."
)
INSUFFICIENT_EVIDENCE_ANSWER = (
    "The retrieved repository code does not provide enough verifiable evidence "
    "to answer this question. Try a more specific symbol, file, or behavior."
)

logger = logging.getLogger(__name__)


def _default_search(query: str, limit: int = 5, repo_id: Optional[str] = None):
    from app.retrieval.hybrid_search import hybrid_search

    return hybrid_search(query, limit=limit, repo_id=repo_id)


def _default_rerank(query: str, results: List[Dict[str, Any]], limit: int = 5):
    from app.retrieval.reranker import rerank_results

    return rerank_results(query, results, limit=limit)


def _graph_symbols_for_chunks(
    chunks: List[Dict[str, Any]], repo_id: str, depth: int = 1
) -> List[Dict[str, Any]]:
    """Attach nearby dependency-graph symbols for the top retrieved chunks."""
    import networkx as nx
    from app.graph.graph_builder import build_code_graph

    data = load_mock_data(repo_id=repo_id)
    symbol_index = {
        (symbol["file_path"], symbol.get("symbol_name")): symbol["symbol_id"]
        for symbol in data["symbols"]
    }
    graph = build_code_graph(repo_id=repo_id)
    seen = set()
    related: List[Dict[str, Any]] = []
    for chunk in chunks[:3]:
        symbol_id = symbol_index.get((chunk.get("file_path"), chunk.get("symbol_name")))
        if not symbol_id or symbol_id not in graph:
            continue
        distances = nx.single_source_shortest_path_length(
            graph, symbol_id, cutoff=depth
        )
        for related_id, distance in distances.items():
            if related_id == symbol_id or related_id in seen:
                continue
            seen.add(related_id)
            symbol = graph.nodes[related_id]
            related.append(
                {
                    "symbol_id": related_id,
                    "repo_id": symbol.get("repo_id", ""),
                    "symbol_name": symbol["symbol_name"],
                    "qualified_name": symbol.get("qualified_name", ""),
                    "symbol_type": symbol["symbol_type"],
                    "file_path": symbol["file_path"],
                    "start_line": symbol["start_line"],
                    "end_line": symbol["end_line"],
                    "distance": distance,
                }
            )
    return related


class RagPipeline:
    """Answer a repository question from hybrid retrieval and a local LLM."""

    def __init__(
        self,
        llm: Optional[Any] = None,
        search_fn: Optional[SearchFn] = None,
        rerank_fn: Optional[RerankFn] = None,
    ) -> None:
        self.llm = llm if llm is not None else OllamaLLMClient()
        self.search_fn = search_fn
        self.rerank_fn = rerank_fn

    def require_repository(self, repo_id: str) -> None:
        """Raise when repo_id is not present in the active dataset."""
        known = {item["repo_id"] for item in list_repositories()}
        if repo_id not in known:
            raise RepositoryNotFoundError(repo_id)

    def prepare(
        self,
        query: str,
        repo_id: str,
        top_k: Optional[int] = None,
        token_budget: Optional[int] = None,
        use_graph: bool = True,
        graph_hop_depth: int = 2,
        history: Optional[List[Dict[str, str]]] = None,
        condensed_query: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Retrieve, rerank, and assemble a token-budgeted prompt context."""
        self.require_repository(repo_id)
        retrieval_query = condensed_query or query
        limit = top_k or settings.default_top_k
        budget = settings.default_token_budget if token_budget is None else token_budget
        search = self.search_fn or _default_search
        candidates = search(retrieval_query, limit=max(limit * 6, limit), repo_id=repo_id)
        # Enforce repository isolation even when a search provider ignores its filter.
        candidates = [item for item in candidates if item.get("repo_id") == repo_id]

        if settings.enable_reranker and candidates:
            rerank = self.rerank_fn or _default_rerank
            try:
                ranked = rerank(
                    retrieval_query, candidates, limit=max(limit * 2, limit)
                )
                if ranked and all(
                    isinstance(item.get("rerank_score"), (int, float))
                    and not isinstance(item.get("rerank_score"), bool)
                    for item in ranked
                ):
                    ranked = [
                        item
                        for item in ranked
                        if item["rerank_score"] >= settings.min_rerank_score
                    ]
                    if not ranked:
                        logger.info(
                            "No retrieved chunks met the relevance threshold for %s",
                            repo_id,
                        )
            except Exception:
                logger.exception(
                    "Reranking failed for %s; preserving hybrid retrieval order",
                    repo_id,
                )
                ranked = list(candidates)[: max(limit * 2, limit)]
        else:
            ranked = list(candidates)[: max(limit * 2, limit)]

        graph_symbols: List[Dict[str, Any]] = []
        if use_graph and ranked:
            graph_symbols = _graph_symbols_for_chunks(
                ranked, repo_id=repo_id, depth=graph_hop_depth
            )

        assembled = build_context_with_metadata(
            ranked,
            max_chunks=limit,
            max_tokens=budget,
            graph_symbols=graph_symbols,
        )
        assembled["repo_id"] = repo_id
        assembled["query"] = query
        assembled["condensed_query"] = retrieval_query
        assembled["history"] = history or []
        return assembled

    def condense_query(
        self,
        query: str,
        repo_id: str,
        history: List[Dict[str, str]],
    ) -> str:
        """Rewrite a follow-up against repository-scoped conversation history."""
        if not history or not any(
            item.get("role") == "assistant" and item.get("content")
            for item in history
            if isinstance(item, dict)
        ):
            return query
        try:
            messages = build_condensation_messages(repo_id, query, history)
            condensed = self.llm.generate(messages).strip()
            if not condensed:
                return query
            return condensed[:1000]
        except Exception:
            logger.warning(
                "Query condensation failed; using the original query",
                exc_info=True,
            )
            return query

    def _payload(self, prepared: Dict[str, Any], answer: str) -> Dict[str, Any]:
        citations = prepared.get("citations") or []
        return {
            "repo_id": prepared.get("repo_id", ""),
            "query": prepared.get("query", ""),
            "condensed_query": prepared.get(
                "condensed_query",
                prepared.get("query", ""),
            ),
            "answer": answer,
            "citations": citations,
            "validation": validate_citations(
                answer,
                citations,
                evidence_chunks=prepared.get("selected_chunks") or [],
                repo_id=prepared.get("repo_id"),
            ),
            "budget": prepared.get("budget") or {},
        }

    def _final_payload(self, prepared: Dict[str, Any], answer: str) -> Dict[str, Any]:
        payload = self._payload(prepared, answer)
        if self._has_valid_referenced_citation(payload):
            return payload
        payload = self._payload(prepared, INSUFFICIENT_EVIDENCE_ANSWER)
        # Do not attach unused retrieved sources to an answer that declines to
        # make repository claims.
        payload["citations"] = []
        payload["validation"] = validate_citations(
            INSUFFICIENT_EVIDENCE_ANSWER, [], repo_id=prepared.get("repo_id")
        )
        return payload

    @staticmethod
    def _has_valid_referenced_citation(payload: Dict[str, Any]) -> bool:
        citations = payload["citations"]
        validation = payload["validation"]
        known_ids = {item["citation_id"] for item in citations}
        return validation["valid"] and bool(
            known_ids.intersection(validation["referenced"])
        )

    @staticmethod
    def _citation_retry_messages(
        prepared: Dict[str, Any],
        previous_answer: str,
    ) -> List[BaseMessage]:
        return build_citation_retry_messages(
            repo_id=prepared.get("repo_id", ""),
            question=prepared.get("query", ""),
            context=prepared.get("context", ""),
            citations=prepared.get("citations") or [],
            previous_answer=previous_answer,
        )

    def answer(
        self,
        query: str,
        repo_id: str,
        top_k: Optional[int] = None,
        token_budget: Optional[int] = None,
        use_graph: bool = True,
        graph_hop_depth: int = 2,
        history: Optional[List[Dict[str, str]]] = None,
        condensed_query: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Return a complete answer with citations and validation."""
        prepared = self.prepare(
            query,
            repo_id,
            top_k=top_k,
            token_budget=token_budget,
            use_graph=use_graph,
            graph_hop_depth=graph_hop_depth,
            history=history,
            condensed_query=condensed_query,
        )
        if not prepared.get("context"):
            return self._payload(prepared, NO_CONTEXT_ANSWER)

        messages = build_chat_messages(
            repo_id,
            query,
            prepared["context"],
            history=history,
        )
        text = self.llm.generate(messages)
        payload = self._payload(prepared, text)
        if self._has_valid_referenced_citation(payload):
            return payload

        retry_messages = self._citation_retry_messages(prepared, text)
        retry_answer = self.llm.generate(retry_messages)
        return self._final_payload(prepared, retry_answer)

    async def stream_tokens(self, prepared: Dict[str, Any]):
        """Yield the validated initial answer or one citation-repair answer."""
        messages = build_chat_messages(
            prepared.get("repo_id", ""),
            prepared.get("query", ""),
            prepared.get("context", ""),
            history=prepared.get("history"),
        )
        initial_tokens = []
        try:
            async for token in self.llm.astream(messages):
                if token:
                    initial_tokens.append(token)
        except Exception:
            for token in initial_tokens:
                yield token
            raise

        initial_answer = "".join(initial_tokens)
        payload = self._payload(prepared, initial_answer)
        if self._has_valid_referenced_citation(payload):
            final_tokens = initial_tokens
        else:
            retry_messages = self._citation_retry_messages(prepared, initial_answer)
            final_tokens = []
            try:
                async for token in self.llm.astream(retry_messages):
                    if token:
                        final_tokens.append(token)
            except Exception:
                for token in final_tokens:
                    yield token
                raise

        final_answer = "".join(final_tokens)
        final_payload = self._final_payload(prepared, final_answer)
        for token in [final_payload["answer"]]:
            yield token
