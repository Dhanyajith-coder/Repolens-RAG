import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from app.config import settings


class ConversationStore:
    """Persistent SQLite storage for repository-isolated chat history."""

    MAX_MESSAGES = 20
    MAX_MESSAGE_LENGTH = 4000

    def __init__(self, db_path: Optional[Path] = None) -> None:
        path = db_path or settings.sqlite_db_path
        self.db_path = Path(path) if path is not None else Path("conversations.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.db_path), timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with self._lock:
            connection = self._connect()
            try:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS conversations (
                        conversation_id TEXT NOT NULL,
                        repo_id TEXT NOT NULL,
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        PRIMARY KEY (repo_id, conversation_id)
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS conversation_messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        repo_id TEXT NOT NULL,
                        conversation_id TEXT NOT NULL,
                        role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                        content TEXT NOT NULL,
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (repo_id, conversation_id)
                            REFERENCES conversations(repo_id, conversation_id)
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_conversation_messages_order
                    ON conversation_messages(repo_id, conversation_id, id)
                    """
                )
                connection.commit()
            finally:
                connection.close()

    def new_conversation_id(self) -> str:
        return str(uuid.uuid4())

    def ensure_conversation(self, conversation_id: Optional[str], repo_id: str) -> str:
        result = conversation_id.strip() if isinstance(conversation_id, str) else ""
        if not result:
            result = self.new_conversation_id()
        if len(result) > 128:
            raise ValueError("conversation_id must be 128 characters or fewer")

        with self._lock:
            connection = self._connect()
            try:
                connection.execute(
                    """
                    INSERT OR IGNORE INTO conversations (repo_id, conversation_id)
                    VALUES (?, ?)
                    """,
                    (repo_id, result),
                )
                connection.commit()
            finally:
                connection.close()
        return result

    def get_history(self, conversation_id: str, repo_id: str) -> List[Dict[str, str]]:
        connection = self._connect()
        try:
            rows = connection.execute(
                """
                SELECT role, substr(content, 1, ?) AS content
                FROM (
                    SELECT id, role, content
                    FROM conversation_messages
                    WHERE repo_id = ? AND conversation_id = ?
                    ORDER BY id DESC
                    LIMIT ?
                )
                ORDER BY id ASC
                """,
                (
                    self.MAX_MESSAGE_LENGTH,
                    repo_id,
                    conversation_id,
                    self.MAX_MESSAGES,
                ),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def seed_history(
        self,
        conversation_id: str,
        repo_id: str,
        history: List[Dict[str, str]],
    ) -> List[Dict[str, str]]:
        accepted: List[Dict[str, str]] = []
        messages = history[-self.MAX_MESSAGES:] if isinstance(history, list) else []
        for message in messages:
            if not isinstance(message, dict):
                continue
            role = message.get("role")
            content = message.get("content")
            if not isinstance(role, str) or role not in {"user", "assistant"}:
                continue
            if not isinstance(content, str) or not content.strip():
                continue
            accepted.append(
                {
                    "role": role,
                    "content": content[: self.MAX_MESSAGE_LENGTH],
                }
            )

        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                """
                SELECT role, substr(content, 1, ?) AS content
                FROM (
                    SELECT id, role, content
                    FROM conversation_messages
                    WHERE repo_id = ? AND conversation_id = ?
                    ORDER BY id DESC
                    LIMIT ?
                )
                ORDER BY id ASC
                """,
                (
                    self.MAX_MESSAGE_LENGTH,
                    repo_id,
                    conversation_id,
                    self.MAX_MESSAGES,
                ),
            ).fetchall()
            if existing:
                connection.rollback()
                return [dict(row) for row in existing]
            if accepted:
                connection.executemany(
                    """
                    INSERT INTO conversation_messages
                        (repo_id, conversation_id, role, content)
                    VALUES (?, ?, ?, ?)
                    """,
                    [
                        (repo_id, conversation_id, item["role"], item["content"])
                        for item in accepted
                    ],
                )
            connection.commit()
            return accepted
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def add_turn(
        self,
        conversation_id: str,
        repo_id: str,
        user_message: str,
        assistant_message: str,
    ) -> None:
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "INSERT INTO conversation_messages "
                "(repo_id, conversation_id, role, content) VALUES (?, ?, 'user', ?)",
                (repo_id, conversation_id, user_message[: self.MAX_MESSAGE_LENGTH]),
            )
            connection.execute(
                "INSERT INTO conversation_messages "
                "(repo_id, conversation_id, role, content) VALUES (?, ?, 'assistant', ?)",
                (
                    repo_id,
                    conversation_id,
                    assistant_message[: self.MAX_MESSAGE_LENGTH],
                ),
            )
            connection.execute(
                """
                UPDATE conversations
                SET updated_at = CURRENT_TIMESTAMP
                WHERE repo_id = ? AND conversation_id = ?
                """,
                (repo_id, conversation_id),
            )
            connection.execute(
                """
                DELETE FROM conversation_messages
                WHERE repo_id = ? AND conversation_id = ?
                  AND id NOT IN (
                    SELECT id
                    FROM conversation_messages
                    WHERE repo_id = ? AND conversation_id = ?
                    ORDER BY id DESC
                    LIMIT ?
                )
                """,
                (
                    repo_id,
                    conversation_id,
                    repo_id,
                    conversation_id,
                    self.MAX_MESSAGES,
                ),
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
