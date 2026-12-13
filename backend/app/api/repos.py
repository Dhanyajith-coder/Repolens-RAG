from collections import defaultdict
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.cache import metadata_cache
from app.errors import FileNotFoundInRepoError, RepositoryNotFoundError
from app.retrieval.data_loader import list_repositories, load_mock_data
from app.services.repository_ingestion import (
    RepositoryIngestionError,
    ingest_github_repository,
)

router = APIRouter(prefix="/api/repos", tags=["Repositories"])


class RepositoryIngestionRequest(BaseModel):
    repo_url: str = Field(..., min_length=1, max_length=2048)
    ref: Optional[str] = Field(default=None, max_length=1024)


def _require_repo(repo_id: str) -> None:
    known = {repo["repo_id"] for repo in list_repositories()}
    if repo_id not in known:
        raise RepositoryNotFoundError(repo_id)


@router.get("")
def get_repositories() -> Dict[str, Any]:
    """List available indexed repositories."""
    cached = metadata_cache.get(("repos_list",))
    if cached is not None:
        return cached
    payload = {"repositories": list_repositories()}
    metadata_cache.set(("repos_list",), payload)
    return payload


@router.post("/ingest", status_code=201)
def ingest_repository(request: RepositoryIngestionRequest) -> Dict[str, Any]:
    """Index a public GitHub repository for the existing repository APIs."""
    try:
        return ingest_github_repository(request.repo_url, request.ref)
    except RepositoryIngestionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/{repo_id:path}/files")
def get_repository_files(repo_id: str) -> Dict[str, Any]:
    """List files, chunk counts, and symbols within a repository."""
    _require_repo(repo_id)
    data = load_mock_data(repo_id=repo_id)

    files_map: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"file_path": "", "chunk_count": 0, "symbols": []}
    )
    for chunk in data["chunks"]:
        fp = chunk["file_path"]
        entry = files_map[fp]
        entry["file_path"] = fp
        entry["chunk_count"] += 1

    for sym in data["symbols"]:
        fp = sym["file_path"]
        entry = files_map[fp]
        entry["file_path"] = fp
        entry["symbols"].append(
            {
                "symbol_id": sym["symbol_id"],
                "symbol_name": sym["symbol_name"],
                "symbol_type": sym["symbol_type"],
                "start_line": sym["start_line"],
                "end_line": sym["end_line"],
            }
        )

    files_list: List[Dict[str, Any]] = sorted(
        files_map.values(), key=lambda item: item["file_path"]
    )
    return {"repo_id": repo_id, "files": files_list}


@router.get("/{repo_id:path}/file")
def get_file_content(
    repo_id: str, path: str = Query(..., min_length=1)
) -> Dict[str, Any]:
    """Return indexed chunk text without presenting it as a complete source file."""
    _require_repo(repo_id)
    normalized = path.replace("\\", "/")
    data = load_mock_data(repo_id=repo_id)

    matching_chunks = [
        chunk
        for chunk in data["chunks"]
        if chunk["file_path"].replace("\\", "/") == normalized
    ]
    if not matching_chunks:
        raise FileNotFoundInRepoError(file_path=normalized, repo_id=repo_id)

    matching_chunks.sort(key=lambda item: (int(item.get("start_line", 0)), item["chunk_id"]))
    content = "\n\n".join(chunk.get("content") or "" for chunk in matching_chunks)

    return {
        "repo_id": repo_id,
        "file_path": normalized,
        "source_available": False,
        "total_lines": None,
        "content": content,
        "chunks": matching_chunks,
    }
