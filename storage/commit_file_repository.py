"""SQLite persistence for repository commit-to-file blob mappings."""

from __future__ import annotations

from collections.abc import Sequence
import re
from typing import Any

from ingestion.git_tree_reader import GitTreeEntry
from storage.database import get_connection, initialize_database

_SHA_RE = re.compile(r"[0-9a-fA-F]{40}")
_MAPPING_COLUMNS = ("repository", "commit_sha", "file_path", "blob_sha")


class FileMappingConflictError(ValueError):
    """Raised when a path maps to different blobs in the same commit."""


def _validate_repository(repository: str) -> str:
    if not isinstance(repository, str) or not repository.strip():
        raise ValueError("repository must be a non-empty string.")
    return repository.strip()


def _validate_commit_sha(commit_sha: str) -> str:
    if not isinstance(commit_sha, str) or _SHA_RE.fullmatch(commit_sha) is None:
        raise ValueError("commit_sha must be a full 40-character hexadecimal SHA.")
    return commit_sha.lower()


def _validated_mappings(entries: Sequence[GitTreeEntry]) -> dict[str, str]:
    if not isinstance(entries, Sequence) or isinstance(entries, (str, bytes, bytearray)):
        raise ValueError("entries must be a sequence of GitTreeEntry objects.")

    mappings: dict[str, str] = {}
    for entry in entries:
        if not isinstance(entry, GitTreeEntry):
            raise ValueError("entries must contain only GitTreeEntry objects.")
        if not isinstance(entry.path, str) or not entry.path:
            raise ValueError("GitTreeEntry paths must be non-empty strings.")
        if not isinstance(entry.blob_sha, str) or _SHA_RE.fullmatch(entry.blob_sha) is None:
            raise ValueError("GitTreeEntry blob_sha values must be full 40-character SHAs.")

        blob_sha = entry.blob_sha.lower()
        existing_blob_sha = mappings.get(entry.path)
        if existing_blob_sha is not None and existing_blob_sha != blob_sha:
            raise FileMappingConflictError(
                "A commit cannot map one file path to multiple blob SHAs."
            )
        mappings[entry.path] = blob_sha

    return mappings


def _row_to_mapping(row: tuple[Any, ...]) -> dict[str, str]:
    return dict(zip(_MAPPING_COLUMNS, row))


def store_commit_file_mappings(
    repository: str,
    commit_sha: str,
    entries: Sequence[GitTreeEntry],
) -> int:
    """Store file paths and their existing Git blob SHAs for one commit.

    Exact duplicate mappings are ignored, making repeated calls idempotent.
    Returns the number of new file mappings inserted.
    """
    clean_repository = _validate_repository(repository)
    clean_commit_sha = _validate_commit_sha(commit_sha)
    mappings = _validated_mappings(entries)

    initialize_database()
    connection = get_connection()
    inserted_count = 0
    try:
        with connection:
            for file_path, blob_sha in mappings.items():
                cursor = connection.execute(
                    """
                    INSERT INTO commit_file_mappings (
                        repository,
                        commit_sha,
                        file_path,
                        blob_sha
                    ) VALUES (?, ?, ?, ?)
                    ON CONFLICT (repository, commit_sha, file_path) DO NOTHING;
                    """,
                    (
                        clean_repository,
                        clean_commit_sha,
                        file_path,
                        blob_sha,
                    ),
                )
                if cursor.rowcount == 1:
                    inserted_count += 1
                    continue

                existing = connection.execute(
                    """
                    SELECT blob_sha
                    FROM commit_file_mappings
                    WHERE repository = ? AND commit_sha = ? AND file_path = ?;
                    """,
                    (clean_repository, clean_commit_sha, file_path),
                ).fetchone()
                if existing is None:  # pragma: no cover - defensive guard
                    raise RuntimeError("Unable to verify an existing file mapping.")
                if existing[0] != blob_sha:
                    raise FileMappingConflictError(
                        "A commit cannot map one file path to multiple blob SHAs."
                    )
    finally:
        connection.close()

    return inserted_count


def get_commit_file_mappings(
    repository: str,
    commit_sha: str,
) -> list[dict[str, str]]:
    """Return all file paths and blob SHAs stored for one repository commit."""
    clean_repository = _validate_repository(repository)
    clean_commit_sha = _validate_commit_sha(commit_sha)

    initialize_database()
    connection = get_connection()
    try:
        rows = connection.execute(
            """
            SELECT repository, commit_sha, file_path, blob_sha
            FROM commit_file_mappings
            WHERE repository = ? AND commit_sha = ?
            ORDER BY file_path ASC;
            """,
            (clean_repository, clean_commit_sha),
        ).fetchall()
    finally:
        connection.close()

    return [_row_to_mapping(row) for row in rows]
