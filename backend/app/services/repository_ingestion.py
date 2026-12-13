"""Connect the existing secure ingestion pipeline to the backend repository index."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import shutil
import sys
import tempfile
import uuid

from app.cache import metadata_cache
from app.config import PROJECT_DIR, settings
from app.retrieval.data_loader import (
    get_indexed_repository_dir,
    load_jsonl,
    list_repositories,
)
from app.retrieval.schema_validator import validate_records
from app.retrieval.vector_search import replace_repository_chunks

if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from ingestion.commit_resolver import (
    CommitNotFoundError,
    CommitResolutionError,
    CommitResolutionNetworkError,
    CommitResolutionTimeoutError,
    InvalidGitReferenceError,
    resolve_commit_sha,
)
from ingestion.file_content_extractor import extract_file_contents
from ingestion.file_filter import filter_files
from ingestion.git_tree_reader import read_git_tree
from ingestion.repository_cloner import (
    InvalidRepositoryError,
    RepositoryCloneError,
    RepositoryCloneNetworkError,
    RepositoryCloneTimeoutError,
    RepositoryTooLargeError,
    clone_repository,
)
from ingestion.url_validator import InvalidRepositoryURLError, validate_github_url
from storage.jsonl_exporter import export_jsonl_files

logger = logging.getLogger(__name__)

MAX_INGESTED_FILES = 5_000
MAX_INGESTED_SOURCE_BYTES = 50 * 1024 * 1024


class RepositoryIngestionError(RuntimeError):
    """Expected ingestion failure with an HTTP status and client-facing message."""

    def __init__(self, message: str, status_code: int, code: str = "job_failed") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def _resolve_requested_commit(repo_url: str, requested_ref: str | None) -> str | None:
    if requested_ref is None or not requested_ref.strip():
        return None

    try:
        return resolve_commit_sha(
            validate_github_url(repo_url),
            requested_ref.strip(),
        )
    except InvalidRepositoryURLError as exc:
        raise RepositoryIngestionError(str(exc), 422, "ssrf_blocked") from exc
    except InvalidGitReferenceError as exc:
        raise RepositoryIngestionError(str(exc), 422, "invalid_ref") from exc
    except CommitNotFoundError as exc:
        raise RepositoryIngestionError(str(exc), 404, "repository_not_found") from exc
    except CommitResolutionTimeoutError as exc:
        raise RepositoryIngestionError(str(exc), 504, "network_error") from exc
    except CommitResolutionNetworkError as exc:
        raise RepositoryIngestionError(str(exc), 502, "network_error") from exc
    except CommitResolutionError as exc:
        raise RepositoryIngestionError(str(exc), 502, "github_error") from exc


def _publish_repository_metadata(
    repository_dir: Path,
    *,
    repo_id: str,
    repo_url: str,
    commit_sha: str,
    requested_ref: str | None,
) -> None:
    metadata = {
        "repo_id": repo_id,
        "repo_url": repo_url,
        "commit_sha": commit_sha,
        "requested_ref": requested_ref,
        "indexed_at": datetime.now(timezone.utc).isoformat(),
    }
    temporary_path = repository_dir / f".m-{uuid.uuid4().hex[:8]}.tmp"
    metadata_path = repository_dir / "repository.json"
    try:
        with temporary_path.open("w", encoding="utf-8", newline="\n") as metadata_file:
            json.dump(metadata, metadata_file, ensure_ascii=False, separators=(",", ":"))
            metadata_file.write("\n")
            metadata_file.flush()
            os.fsync(metadata_file.fileno())
        os.replace(temporary_path, metadata_path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def _publish_staged_repository(staging_dir: Path, repository_dir: Path) -> Path | None:
    backup_dir: Path | None = None
    if repository_dir.exists():
        if not repository_dir.is_dir():
            raise RepositoryIngestionError(
                "The repository's indexed data path is not a directory.",
                500,
            )
        backup_dir = repository_dir.parent / f".rb-{uuid.uuid4().hex[:8]}"
        os.replace(repository_dir, backup_dir)

    try:
        os.replace(staging_dir, repository_dir)
    except OSError:
        if backup_dir is not None and backup_dir.exists():
            os.replace(backup_dir, repository_dir)
        raise

    return backup_dir


def _restore_published_repository(
    staging_dir: Path,
    repository_dir: Path,
    backup_dir: Path | None,
) -> None:
    """Restore the previous published files without discarding the new staging data."""
    if repository_dir.exists():
        os.replace(repository_dir, staging_dir)
    if backup_dir is not None and backup_dir.exists():
        os.replace(backup_dir, repository_dir)


def _raise_clone_error(error: RepositoryCloneError) -> RepositoryIngestionError:
    if isinstance(error, RepositoryTooLargeError):
        return RepositoryIngestionError(str(error), 413, "repo_too_large")
    if isinstance(error, RepositoryCloneTimeoutError):
        return RepositoryIngestionError(str(error), 504, "network_error")
    if isinstance(error, RepositoryCloneNetworkError):
        return RepositoryIngestionError(str(error), 502, "network_error")
    if isinstance(error, InvalidRepositoryError):
        return RepositoryIngestionError(str(error), 404, "repository_not_found")
    return RepositoryIngestionError(str(error), 502, "job_failed")


def ingest_github_repository(
    repo_url: str,
    requested_ref: str | None = None,
) -> dict[str, object]:
    """Clone, parse, persist, and index one public GitHub repository."""
    try:
        validated_repo = validate_github_url(repo_url)
    except InvalidRepositoryURLError as exc:
        raise RepositoryIngestionError(str(exc), 422, "ssrf_blocked") from exc

    commit_sha = _resolve_requested_commit(validated_repo.canonical_url, requested_ref)
    repo_id = f"{validated_repo.owner}/{validated_repo.repo}"
    repository_dir = get_indexed_repository_dir(repo_id)
    repository_root = Path(settings.indexed_repositories_dir)
    if repository_root.is_symlink():
        raise RepositoryIngestionError(
            "The indexed repository directory must not be a symbolic link.",
            500,
        )
    repository_root.mkdir(parents=True, exist_ok=True)
    if repository_dir.is_symlink():
        raise RepositoryIngestionError(
            "The repository's indexed data path must not be a symbolic link.",
            500,
        )

    try:
        with clone_repository(validated_repo, commit_sha=commit_sha) as cloned_repo:
            resolved_commit_sha = cloned_repo.head.commit.hexsha
            tree_entries = read_git_tree(cloned_repo, resolved_commit_sha)
            filtered_files = filter_files(tree_entries)

            if len(filtered_files.included) > MAX_INGESTED_FILES:
                raise RepositoryIngestionError(
                    f"Repository contains more than {MAX_INGESTED_FILES} indexable files.",
                    413,
                    "repo_too_large",
                )
            total_source_bytes = sum(entry.size for entry in filtered_files.included)
            if total_source_bytes > MAX_INGESTED_SOURCE_BYTES:
                raise RepositoryIngestionError(
                    "Repository source files exceed the 50 MB indexing limit.",
                    413,
                    "repo_too_large",
                )
            if not any(
                Path(entry.path).suffix.lower() in {".py", ".pyi"}
                for entry in filtered_files.included
            ):
                raise RepositoryIngestionError(
                    "No Python source files were found. This ingestion path currently "
                    "supports small repositories containing Python code.",
                    422,
                    "unsupported_repository",
                )

            extracted = extract_file_contents(
                cloned_repo,
                resolved_commit_sha,
                filtered_files,
            )
            if not any(
                Path(item.path).suffix.lower() in {".py", ".pyi"}
                for item in extracted.extracted
            ):
                raise RepositoryIngestionError(
                    "No readable Python source files were found in the repository.",
                    422,
                    "unsupported_repository",
                )

        staging_dir = Path(
            tempfile.mkdtemp(prefix=".ri-", dir=repository_root)
        )
        try:
            export_jsonl_files(
                extracted,
                repo_id,
                resolved_commit_sha,
                staging_dir,
            )
            records = {
                name: load_jsonl(f"{name}.jsonl", data_dir=staging_dir)
                for name in ("chunks", "symbols", "relationships")
            }
            validation_errors = validate_records(
                records["chunks"],
                records["symbols"],
                records["relationships"],
            )
            if validation_errors:
                details = "; ".join(validation_errors[:3])
                raise RepositoryIngestionError(
                    f"Generated index records failed validation: {details}",
                    500,
                )
            if not records["chunks"]:
                raise RepositoryIngestionError(
                    "No indexable content was produced from the Python repository.",
                    422,
                    "unsupported_repository",
                )

            _publish_repository_metadata(
                staging_dir,
                repo_id=repo_id,
                repo_url=validated_repo.canonical_url,
                commit_sha=resolved_commit_sha,
                requested_ref=requested_ref.strip() if requested_ref and requested_ref.strip() else None,
            )
            backup_dir = _publish_staged_repository(staging_dir, repository_dir)
            try:
                replace_repository_chunks(records["chunks"], repo_id)
            except Exception as exc:
                logger.exception("Failed to replace vectors for %s", repo_id)
                _restore_published_repository(staging_dir, repository_dir, backup_dir)
                raise RepositoryIngestionError(
                    "Embedding or ChromaDB indexing failed. The previous repository "
                    "index was restored; check the embedding model and retry.",
                    503,
                    "index_failed",
                ) from exc
            if backup_dir is not None and backup_dir.exists():
                try:
                    shutil.rmtree(backup_dir)
                except OSError:
                    logger.warning("Could not remove previous index backup %s", backup_dir)
        finally:
            if staging_dir.exists():
                shutil.rmtree(staging_dir)
    except RepositoryIngestionError:
        raise
    except RepositoryCloneError as exc:
        raise _raise_clone_error(exc) from exc

    metadata_cache.clear()
    repository = next(
        (item for item in list_repositories() if item["repo_id"] == repo_id),
        None,
    )
    if repository is None:
        raise RepositoryIngestionError(
            "Repository indexing finished, but the repository was not registered.",
            500,
        )
    return {
        "job_id": str(uuid.uuid4()),
        "repository": repository,
        "message": (
            f"Indexed {repo_id} at {resolved_commit_sha[:7]} "
            f"({repository['file_count']} files, {repository['symbol_count']} symbols)."
        ),
    }
