from typing import Any, Dict, List, Optional

from app.retrieval.keyword_search import keyword_search
from app.retrieval.vector_search import vector_search


def hybrid_search(
    query: str,
    limit: int = 5,
    rrf_k: int = 60,
    repo_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Combine keyword and vector search results using Reciprocal Rank Fusion (RRF)."""
    if not query or not query.strip():
        return []

    keyword_results = keyword_search(query, limit=limit, repo_id=repo_id)
    vector_results = vector_search(query, limit=limit, repo_id=repo_id)

    scores: Dict[str, float] = {}
    combined_results: Dict[str, Dict[str, Any]] = {}

    for rank, result in enumerate(keyword_results, start=1):
        chunk_id = result["chunk_id"]
        scores[chunk_id] = scores.get(chunk_id, 0.0) + (1.0 / (rrf_k + rank))

        combined_results[chunk_id] = {
            "chunk_id": chunk_id,
            "repo_id": result.get("repo_id", ""),
            "commit_sha": result.get("commit_sha", ""),
            "blob_sha": result.get("blob_sha", ""),
            "file_path": result["file_path"],
            "symbol_name": result.get("symbol_name", ""),
            "start_line": result.get("start_line", 0),
            "end_line": result.get("end_line", 0),
            "chunk_type": result.get("chunk_type", "code"),
            "content": result["content"],
        }

    for rank, result in enumerate(vector_results, start=1):
        metadata = result.get("metadata") or {}
        chunk_id = metadata.get("chunk_id")

        if chunk_id is None:
            matching = [
                key
                for key, value in combined_results.items()
                if value["content"] == result["content"]
            ]
            if matching:
                chunk_id = matching[0]
            else:
                chunk_id = (
                    metadata.get("file_path", "") + "::" + result["content"][:50]
                )

        scores[chunk_id] = scores.get(chunk_id, 0.0) + (1.0 / (rrf_k + rank))

        if chunk_id not in combined_results:
            combined_results[chunk_id] = {
                "chunk_id": chunk_id,
                "repo_id": metadata.get("repo_id", ""),
                "commit_sha": metadata.get("commit_sha", ""),
                "blob_sha": metadata.get("blob_sha", ""),
                "file_path": metadata.get("file_path", "Unknown file"),
                "symbol_name": metadata.get("symbol_name", ""),
                "start_line": metadata.get("start_line", 0),
                "end_line": metadata.get("end_line", 0),
                "chunk_type": metadata.get("chunk_type", "code"),
                "content": result["content"],
            }

    ranked_results = sorted(
        combined_results.values(),
        key=lambda item: scores[item["chunk_id"]],
        reverse=True,
    )

    for result in ranked_results:
        result["rrf_score"] = scores[result["chunk_id"]]

    return ranked_results[:limit]
