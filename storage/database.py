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
    """Create the jobs table and indexes if they do not already exist."""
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
    finally:
        connection.close()
