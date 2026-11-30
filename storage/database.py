"""SQLite database connection helper for RepoLens."""

from __future__ import annotations

from pathlib import Path
import sqlite3

STORAGE_DIR = Path(__file__).resolve().parent
DB_PATH = STORAGE_DIR / "repolens.db"


def get_connection() -> sqlite3.Connection:
    """Return a SQLite connection to repolens.db with foreign keys enabled."""
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.execute("PRAGMA foreign_keys = ON;")
    return connection


def initialize_database() -> None:
    """Create RepoLens tables and indexes if they do not already exist."""
    connection = get_connection()
    try:
        with connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    repository TEXT NOT NULL,
                    requested_ref TEXT NOT NULL,
                    commit_sha TEXT,
                    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'completed', 'failed')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    error_message TEXT
                );
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_jobs_repository_commit_sha
                ON jobs (repository, commit_sha);
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS commit_file_mappings (
                    repository TEXT NOT NULL CHECK (length(trim(repository)) > 0),
                    commit_sha TEXT NOT NULL
                        CHECK (
                            length(commit_sha) = 40
                            AND commit_sha NOT GLOB '*[^0-9a-f]*'
                        ),
                    file_path TEXT NOT NULL CHECK (length(file_path) > 0),
                    blob_sha TEXT NOT NULL
                        CHECK (
                            length(blob_sha) = 40
                            AND blob_sha NOT GLOB '*[^0-9a-f]*'
                        ),
                    PRIMARY KEY (repository, commit_sha, file_path)
                );
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_commit_file_mappings_repository_blob
                ON commit_file_mappings (repository, blob_sha);
                """
            )
    finally:
        connection.close()
