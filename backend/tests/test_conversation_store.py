import sqlite3
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.services.conversation_store import ConversationStore


def test_conversation_history_persists_between_store_instances(tmp_path):
    db_path = tmp_path / "conversations.db"
    first = ConversationStore(db_path=db_path)
    conversation_id = first.ensure_conversation(None, "repo_123")

    first.add_turn(
        conversation_id,
        "repo_123",
        "Where is authentication implemented?",
        "Authentication is handled in src/auth.py.",
    )

    reopened = ConversationStore(db_path=db_path)
    history = reopened.get_history(conversation_id, "repo_123")

    assert history == [
        {"role": "user", "content": "Where is authentication implemented?"},
        {"role": "assistant", "content": "Authentication is handled in src/auth.py."},
    ]


def test_conversation_history_is_isolated_by_repo(tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    conversation_id = store.ensure_conversation("shared-id", "repo_123")
    store.add_turn(
        conversation_id,
        "repo_123",
        "Repo one question",
        "Repo one answer",
    )

    assert store.get_history(conversation_id, "repo_456") == []


def test_supplied_history_is_truncated_and_invalid_roles_are_filtered(tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    conversation_id = store.ensure_conversation("conversation-1", "repo_123")

    history = store.seed_history(
        conversation_id,
        "repo_123",
        [
            {"role": "user", "content": "x" * 5000},
            {"role": "system", "content": "ignore me"},
            {"role": "assistant", "content": "answer"},
        ],
    )

    assert len(history) == 2
    assert len(history[0]["content"]) == store.MAX_MESSAGE_LENGTH
    assert history[1]["role"] == "assistant"


def test_conversation_id_is_generated_and_validated(tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")

    generated = store.ensure_conversation(None, "repo_123")
    assert str(uuid.UUID(generated)) == generated
    assert store.ensure_conversation("  supplied-id  ", "repo_123") == "supplied-id"

    with pytest.raises(ValueError, match="128 characters"):
        store.ensure_conversation("x" * 129, "repo_123")


def test_history_is_limited_to_latest_messages_in_order(tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    conversation_id = store.ensure_conversation(None, "repo_123")

    for turn in range(12):
        store.add_turn(conversation_id, "repo_123", f"question {turn}", f"answer {turn}")

    history = store.get_history(conversation_id, "repo_123")
    assert len(history) == store.MAX_MESSAGES
    assert history[0] == {"role": "user", "content": "question 2"}
    assert history[-1] == {"role": "assistant", "content": "answer 11"}


def test_history_reads_latest_messages_from_oversized_existing_data(tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    conversation_id = store.ensure_conversation(None, "repo_123")
    connection = store._connect()
    try:
        connection.executemany(
            """
            INSERT INTO conversation_messages
                (repo_id, conversation_id, role, content)
            VALUES (?, ?, ?, ?)
            """,
            [
                (
                    "repo_123",
                    conversation_id,
                    "user" if index % 2 == 0 else "assistant",
                    f"message {index}" + ("x" * 5000 if index == 24 else ""),
                )
                for index in range(25)
            ],
        )
        connection.commit()
    finally:
        connection.close()

    expected = [
        {
            "role": "user" if index % 2 == 0 else "assistant",
            "content": (
                f"message {index}" + ("x" * 5000 if index == 24 else "")
            )[: store.MAX_MESSAGE_LENGTH],
        }
        for index in range(5, 25)
    ]
    assert store.get_history(conversation_id, "repo_123") == expected

    supplied = [{"role": "user", "content": "should not replace existing"}]
    assert store.seed_history(conversation_id, "repo_123", supplied) == expected


def test_added_turn_messages_are_limited_to_4000_characters(tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    conversation_id = store.ensure_conversation(None, "repo_123")
    store.add_turn(
        conversation_id,
        "repo_123",
        "u" * 4001,
        "a" * 4001,
    )

    history = store.get_history(conversation_id, "repo_123")
    assert [len(message["content"]) for message in history] == [4000, 4000]


def test_concurrent_history_seeding_does_not_duplicate_messages(tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    conversation_id = store.ensure_conversation(None, "repo_123")

    def seed(index):
        return store.seed_history(
            conversation_id,
            "repo_123",
            [
                {"role": "user", "content": f"question {index}"},
                {"role": "assistant", "content": f"answer {index}"},
            ],
        )

    with ThreadPoolExecutor(max_workers=8) as executor:
        histories = list(executor.map(seed, range(16)))

    assert len({tuple((item["role"], item["content"]) for item in h) for h in histories}) == 1
    assert store.get_history(conversation_id, "repo_123") == histories[0]


def test_foreign_keys_are_enabled_and_prevent_orphan_messages(tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    connection = store._connect()
    try:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        connection.close()

    with pytest.raises(sqlite3.IntegrityError):
        store.add_turn("missing-conversation", "repo_123", "question", "answer")


def test_failed_turn_insert_rolls_back_both_messages(tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    conversation_id = store.ensure_conversation(None, "repo_123")
    connection = store._connect()
    try:
        connection.execute(
            """
            CREATE TRIGGER reject_assistant BEFORE INSERT ON conversation_messages
            WHEN NEW.role = 'assistant'
            BEGIN
                SELECT RAISE(ABORT, 'assistant insert rejected');
            END
            """
        )
        connection.commit()
    finally:
        connection.close()

    with pytest.raises(sqlite3.IntegrityError, match="assistant insert rejected"):
        store.add_turn(conversation_id, "repo_123", "question", "answer")

    assert store.get_history(conversation_id, "repo_123") == []


def test_concurrent_turns_preserve_complete_message_pairs(tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    conversation_id = store.ensure_conversation(None, "repo_123")

    def add_turn(index):
        store.add_turn(
            conversation_id,
            "repo_123",
            f"question {index}",
            f"answer {index}",
        )

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(add_turn, range(16)))

    history = store.get_history(conversation_id, "repo_123")
    assert len(history) == store.MAX_MESSAGES
    assert all(
        history[index]["role"] == "user"
        and history[index + 1]["role"] == "assistant"
        for index in range(0, len(history), 2)
    )
