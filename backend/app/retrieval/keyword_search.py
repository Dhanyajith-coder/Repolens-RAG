import re
import sqlite3
from typing import Any, Dict, List, Optional

from app.retrieval.data_loader import load_mock_data


def _sanitize_fts_query(query: str) -> str:
    """Convert a natural-language query into a safe FTS5 OR expression."""
    tokens = re.findall(r"[A-Za-z0-9_]+", query or "")
    if not tokens:
        return ""
    return " OR ".join(f'"{token}"' for token in tokens)


def create_fts_database(repo_id: Optional[str] = None) -> sqlite3.Connection:
    """Create an in-memory SQLite FTS5 database using code chunks."""
    data = load_mock_data(repo_id=repo_id)

    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row

    connection.execute(
        """
        CREATE VIRTUAL TABLE chunks_fts
        USING fts5(
            chunk_id UNINDEXED,
            repo_id UNINDEXED,
            commit_sha UNINDEXED,
            blob_sha UNINDEXED,
            file_path,
            symbol_name,
            start_line UNINDEXED,
            end_line UNINDEXED,
            chunk_type,
            content
        )
        """
    )

    for chunk in data["chunks"]:
        connection.execute(
            """
            INSERT INTO chunks_fts
            (
                chunk_id, repo_id, commit_sha, blob_sha,
                file_path, symbol_name, start_line, end_line,
                chunk_type, content
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                chunk["chunk_id"],
                chunk["repo_id"],
                chunk.get("commit_sha", ""),
                chunk.get("blob_sha", ""),
                chunk["file_path"],
                chunk.get("symbol_name", ""),
                int(chunk.get("start_line", 0)),
                int(chunk.get("end_line", 0)),
                chunk.get("chunk_type", "code"),
                chunk["content"],
            ),
        )

    connection.commit()
    return connection


def keyword_search(
    query: str, limit: int = 5, repo_id: Optional[str] = None
) -> List[Dict[str, Any]]:
    """Search code chunks using SQLite FTS5 BM25 ranking."""
    fts_query = _sanitize_fts_query(query)
    if not fts_query:
        return []

    connection = create_fts_database(repo_id=repo_id)

    try:
        results = connection.execute(
            """
            SELECT
                chunk_id,
                repo_id,
                commit_sha,
                blob_sha,
                file_path,
                symbol_name,
                CAST(start_line AS INTEGER) AS start_line,
                CAST(end_line AS INTEGER) AS end_line,
                chunk_type,
                content,
                bm25(chunks_fts) AS bm25_score
            FROM chunks_fts
            WHERE chunks_fts MATCH ?
            ORDER BY bm25(chunks_fts)
            LIMIT ?
            """,
            (fts_query, limit),
        ).fetchall()

        return [dict(row) for row in results]
    finally:
        connection.close()
