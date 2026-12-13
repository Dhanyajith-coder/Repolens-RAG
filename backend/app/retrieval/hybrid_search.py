from pathlib import PurePosixPath
import logging
from typing import Any, Dict, List, Optional

from app.retrieval.keyword_search import keyword_search
from app.retrieval.vector_search import vector_search


_SOURCE_EXTENSIONS = {
    ".c", ".cc", ".cpp", ".cs", ".go", ".h", ".hpp", ".java", ".js",
    ".jsx", ".kt", ".mjs", ".php", ".py", ".pyi", ".rb", ".rs", ".swift",
    ".ts", ".tsx",
}
_LOCALIZATION_PARTS = {"_locale", "locale", "locales", "translations"}
_TEST_PARTS = {"test", "tests", "spec", "specs"}
_GENERATED_PARTS = {
    ".cache", ".git", ".next", ".nuxt", ".parcel-cache", ".pytest_cache",
    ".ruff_cache", ".tox", ".turbo", ".venv", "build", "coverage", "dist",
    "htmlcov", "node_modules", "out", "target", "vendor", "venv", "__pycache__",
}
logger = logging.getLogger(__name__)


def _retrieval_artifact(path: str) -> bool:
    """Identify localization and generated files that should not displace source."""
    normalized = path.replace("\\", "/").casefold()
    parts = normalized.split("/")
    name = parts[-1]
    suffix = PurePosixPath(name).suffix
    return (
        suffix in {".po", ".pot", ".map"}
        or any(part in _LOCALIZATION_PARTS for part in parts[:-1])
        or any(part in _GENERATED_PARTS for part in parts[:-1])
        or ".min." in name
        or ".bundle." in name
        or ".generated." in name
        or ".gen." in name
        or ".designer." in name
        or name.startswith(("generated_", "generated."))
        or name.endswith(("_pb2.py", "_pb2_grpc.py", "_pb.js", ".pb.go", ".pb.ts"))
    )


def retrieval_path_bonus(path: str) -> float:
    """Prefer implementation source over docs and tests for code questions."""
    normalized = path.replace("\\", "/").casefold()
    if _retrieval_artifact(path):
        return -5.0
    suffix = PurePosixPath(normalized).suffix
    if suffix in _SOURCE_EXTENSIONS and not any(
        part in _TEST_PARTS for part in normalized.split("/")[:-1]
    ):
        return 3.0
    return 0.0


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
    try:
        vector_results = vector_search(query, limit=limit, repo_id=repo_id)
    except Exception:
        # Keep lexical retrieval useful when the optional local embedding model
        # or Chroma query is unavailable. The failure is logged for diagnosis.
        logger.exception("Vector retrieval failed; continuing with keyword results")
        vector_results = []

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

    if repo_id:
        ranked_results = [item for item in ranked_results if item.get("repo_id") == repo_id]

    # Keep translations/generated artifacts out when actual repository material
    # was retrieved. This leaves documentation available as a fallback.
    if any(
        PurePosixPath(item.get("file_path", "").replace("\\", "/")).suffix.casefold()
        in _SOURCE_EXTENSIONS and not _retrieval_artifact(item.get("file_path", ""))
        for item in ranked_results
    ):
        ranked_results = [
            item for item in ranked_results
            if not _retrieval_artifact(item.get("file_path", ""))
        ]

    for result in ranked_results:
        result["rrf_score"] = scores[result["chunk_id"]]

    return ranked_results[:limit]
