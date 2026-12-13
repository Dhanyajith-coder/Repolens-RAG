from functools import lru_cache
from typing import Any, Dict, List

from sentence_transformers import CrossEncoder

from app.config import settings
from app.retrieval.hybrid_search import retrieval_path_bonus


@lru_cache(maxsize=1)
def get_reranker_model() -> CrossEncoder:
    """Lazily load and cache the CrossEncoder reranking model."""
    return CrossEncoder(
        settings.reranker_model_name,
        local_files_only=True,
    )


def rerank_results(
    query: str, results: List[Dict[str, Any]], limit: int = 5
) -> List[Dict[str, Any]]:
    """Rerank search results based on query relevance using a cross-encoder."""
    if not results:
        return []

    reranker_model = get_reranker_model()
    pairs = [
        (
            query,
            f"File: {result.get('file_path', '')}\n"
            f"Symbol: {result.get('symbol_name', '')}\n"
            f"Content: {result.get('content', '')}",
        )
        for result in results
    ]
    scores = reranker_model.predict(pairs)

    reranked_results: List[Dict[str, Any]] = []
    for result, score in zip(results, scores):
        updated_result = result.copy()
        updated_result["rerank_score"] = float(score) + retrieval_path_bonus(
            str(result.get("file_path", ""))
        )
        reranked_results.append(updated_result)

    reranked_results.sort(key=lambda item: item["rerank_score"], reverse=True)
    return reranked_results[:limit]
