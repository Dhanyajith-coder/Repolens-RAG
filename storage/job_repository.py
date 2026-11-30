"""SQLite-backed CRUD operations for RepoLens ingestion jobs."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import uuid

from storage.database import get_connection, initialize_database

VALID_JOB_STATUSES = ("queued", "running", "completed", "failed")
_JOB_COLUMNS = (
    "job_id",
    "repository",
    "requested_ref",
    "commit_sha",
    "status",
    "created_at",
    "updated_at",
    "error_message",
)
_SELECT_JOB_SQL = f"SELECT {', '.join(_JOB_COLUMNS)} FROM jobs"


class JobNotFoundError(LookupError):
    """Raised when a job ID does not exist in the database."""


def _utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def _row_to_job(row: tuple[Any, ...]) -> dict[str, str | None]:
    """Convert a SQLite row tuple into a job dictionary."""
    return dict(zip(_JOB_COLUMNS, row))


def create_job(repository: str, requested_ref: str) -> dict[str, str | None]:
    """Create a new queued ingestion job and persist it in SQLite."""
    if not isinstance(repository, str) or not repository.strip():
        raise ValueError("repository must be a non-empty string.")
    if not isinstance(requested_ref, str) or not requested_ref.strip():
        raise ValueError("requested_ref must be a non-empty string.")

    initialize_database()

    job_id = str(uuid.uuid4())
    now = _utc_now_iso()
    clean_repository = repository.strip()
    clean_ref = requested_ref.strip()

    connection = get_connection()
    try:
        with connection:
            connection.execute(
                """
                INSERT INTO jobs (
                    job_id,
                    repository,
                    requested_ref,
                    commit_sha,
                    status,
                    created_at,
                    updated_at,
                    error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (job_id, clean_repository, clean_ref, None, "queued", now, now, None),
            )
            row = connection.execute(
                f"{_SELECT_JOB_SQL} WHERE job_id = ?;",
                (job_id,),
            ).fetchone()
    finally:
        connection.close()

    if row is None:  # pragma: no cover - defensive guard
        raise RuntimeError(f"Failed to read back newly created job {job_id}.")
    return _row_to_job(row)


def get_job(job_id: str) -> dict[str, str | None] | None:
    """Retrieve a job by its job_id, or return None if it does not exist."""
    if not isinstance(job_id, str) or not job_id.strip():
        return None

    initialize_database()

    connection = get_connection()
    try:
        row = connection.execute(
            f"{_SELECT_JOB_SQL} WHERE job_id = ?;",
            (job_id.strip(),),
        ).fetchone()
    finally:
        connection.close()

    return _row_to_job(row) if row is not None else None


def get_active_job(repository: str, commit_sha: str) -> dict[str, str | None] | None:
    """Return the most recently updated queued or running job for a commit."""
    if (
        not isinstance(repository, str)
        or not repository.strip()
        or not isinstance(commit_sha, str)
        or not commit_sha.strip()
    ):
        return None

    initialize_database()

    connection = get_connection()
    try:
        row = connection.execute(
            f"""
            {_SELECT_JOB_SQL}
            WHERE repository = ? AND commit_sha = ? AND status IN (?, ?)
            ORDER BY updated_at DESC, rowid DESC
            LIMIT 1;
            """,
            (repository.strip(), commit_sha.strip(), "queued", "running"),
        ).fetchone()
    finally:
        connection.close()

    return _row_to_job(row) if row is not None else None


def set_job_commit_sha(job_id: str, commit_sha: str) -> dict[str, str | None]:
    """Set a job's resolved commit SHA and update its timestamp."""
    if not isinstance(job_id, str) or not job_id.strip():
        raise ValueError("job_id must be a non-empty string.")
    if not isinstance(commit_sha, str) or not commit_sha.strip():
        raise ValueError("commit_sha must be a non-empty string.")

    initialize_database()

    clean_job_id = job_id.strip()
    clean_commit_sha = commit_sha.strip()
    updated_at = _utc_now_iso()

    connection = get_connection()
    try:
        with connection:
            cursor = connection.execute(
                """
                UPDATE jobs
                SET commit_sha = ?, updated_at = ?
                WHERE job_id = ?;
                """,
                (clean_commit_sha, updated_at, clean_job_id),
            )
            if cursor.rowcount == 0:
                raise JobNotFoundError(f"Job with id {clean_job_id!r} does not exist.")

            row = connection.execute(
                f"{_SELECT_JOB_SQL} WHERE job_id = ?;",
                (clean_job_id,),
            ).fetchone()
    finally:
        connection.close()

    if row is None:  # pragma: no cover - defensive guard
        raise JobNotFoundError(f"Job with id {clean_job_id!r} does not exist.")
    return _row_to_job(row)


def update_job_status(
    job_id: str,
    status: str,
    error_message: str | None = None,
) -> dict[str, str | None]:
    """Update a job's status, updated_at timestamp, and optional error_message."""
    if not isinstance(job_id, str) or not job_id.strip():
        raise ValueError("job_id must be a non-empty string.")
    if status not in VALID_JOB_STATUSES:
        allowed = ", ".join(VALID_JOB_STATUSES)
        raise ValueError(f"Invalid job status {status!r}. Allowed values: {allowed}.")
    if error_message is not None and not isinstance(error_message, str):
        raise ValueError("error_message must be a string or None.")

    initialize_database()

    clean_job_id = job_id.strip()
    updated_at = _utc_now_iso()

    connection = get_connection()
    try:
        with connection:
            cursor = connection.execute(
                """
                UPDATE jobs
                SET status = ?, updated_at = ?, error_message = ?
                WHERE job_id = ?;
                """,
                (status, updated_at, error_message, clean_job_id),
            )
            if cursor.rowcount == 0:
                raise JobNotFoundError(f"Job with id {clean_job_id!r} does not exist.")

            row = connection.execute(
                f"{_SELECT_JOB_SQL} WHERE job_id = ?;",
                (clean_job_id,),
            ).fetchone()
    finally:
        connection.close()

    if row is None:  # pragma: no cover - defensive guard
        raise JobNotFoundError(f"Job with id {clean_job_id!r} does not exist.")
    return _row_to_job(row)


def get_jobs_by_repository(repository: str) -> list[dict[str, str | None]]:
    """Return all jobs belonging to the specified repository."""
    if not isinstance(repository, str) or not repository.strip():
        return []

    initialize_database()

    connection = get_connection()
    try:
        rows = connection.execute(
            f"{_SELECT_JOB_SQL} WHERE repository = ? ORDER BY created_at ASC, rowid ASC;",
            (repository.strip(),),
        ).fetchall()
    finally:
        connection.close()

    return [_row_to_job(row) for row in rows]
