from collections import defaultdict
import hashlib
import re
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query
import httpx
from pydantic import BaseModel, Field

from app.cache import metadata_cache
from app.errors import FileNotFoundInRepoError, RepositoryNotFoundError
from app.retrieval.data_loader import list_repositories, load_mock_data
from app.services.repository_ingestion import (
    RepositoryIngestionError,
    ingest_github_repository,
)
from app.services.citations import effective_chunk_line_range
from ingestion.secret_scanner import scan_and_redact_secrets

router = APIRouter(prefix="/api/repos", tags=["Repositories"])
_GIT_SHA_RE = re.compile(r"^[0-9a-f]{40}$", re.IGNORECASE)
_GITHUB_OWNER_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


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
    """Return verified source at the indexed commit with its indexed chunks."""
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
    source_available = False
    total_lines = None

    commits = {str(chunk.get("commit_sha") or "").lower() for chunk in matching_chunks}
    blob_shas = {str(chunk.get("blob_sha") or "").lower() for chunk in matching_chunks}
    if (
        _GITHUB_OWNER_REPO_RE.fullmatch(repo_id)
        and len(commits) == 1
        and len(blob_shas) == 1
        and _GIT_SHA_RE.fullmatch(next(iter(commits)))
        and _GIT_SHA_RE.fullmatch(next(iter(blob_shas)))
        and not normalized.startswith("/")
        and all(part not in {"", ".", ".."} for part in normalized.split("/"))
    ):
        commit_sha = next(iter(commits))
        blob_sha = next(iter(blob_shas))
        encoded_path = "/".join(quote(part, safe="") for part in normalized.split("/"))
        source_url = (
            f"https://raw.githubusercontent.com/{repo_id}/"
            f"{commit_sha}/{encoded_path}"
        )
        try:
            response = httpx.get(
                source_url,
                timeout=5.0,
                follow_redirects=False,
            )
            response.raise_for_status()
            source_bytes = response.content
            git_blob_sha = hashlib.sha1(
                b"blob " + str(len(source_bytes)).encode("ascii") + b"\0" + source_bytes
            ).hexdigest()
            if git_blob_sha == blob_sha:
                raw_source = source_bytes.decode("utf-8", errors="strict")
                sanitized_source = scan_and_redact_secrets(raw_source).sanitized_content
                source_lines = sanitized_source.splitlines()
                for chunk in matching_chunks:
                    start_line, end_line = effective_chunk_line_range(chunk)
                    declared_lines = str(chunk.get("content") or "").splitlines()
                    while declared_lines and not declared_lines[0].strip():
                        declared_lines.pop(0)
                    while declared_lines and not declared_lines[-1].strip():
                        declared_lines.pop()
                    in_range = (
                        start_line > 0
                        and end_line >= start_line
                        and end_line <= len(source_lines)
                        and len(declared_lines) == end_line - start_line + 1
                    )
                    source_segment = source_lines[start_line - 1 : end_line]
                    if source_segment and declared_lines:
                        # AST node spans begin at the first token, so leading
                        # indentation on the first line is absent from chunks.
                        source_segment[0] = source_segment[0].lstrip(" \t")
                        declared_lines[0] = declared_lines[0].lstrip(" \t")
                    chunk["source_lines_match"] = bool(
                        in_range
                        and source_segment == declared_lines
                    )
                content = sanitized_source
                source_available = True
                total_lines = len(source_lines)
        except (httpx.HTTPError, UnicodeDecodeError, ValueError):
            # Keep the indexed excerpt fallback available when GitHub cannot
            # supply a verified commit-pinned source file.
            pass

    return {
        "repo_id": repo_id,
        "file_path": normalized,
        "source_available": source_available,
        "total_lines": total_lines,
        "content": content,
        "chunks": matching_chunks,
    }
