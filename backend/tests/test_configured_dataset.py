import json

from fastapi.testclient import TestClient

from app.api import chat as chat_api
from app.config import settings
from app.main import app
from app.retrieval.data_loader import load_mock_data
from app.retrieval.hybrid_search import hybrid_search
from app.services.conversation_store import ConversationStore
from app.services.rag_pipeline import RagPipeline


def _write_dataset(directory, suffix):
    directory.mkdir()
    repo_id = "same-repository"
    commit_sha = f"commit-{suffix}"
    entry_symbol_id = f"entry-{suffix}"
    helper_symbol_id = f"helper-{suffix}"

    chunks = [
        {
            "chunk_id": f"entry-chunk-{suffix}",
            "repo_id": repo_id,
            "commit_sha": commit_sha,
            "blob_sha": f"entry-blob-{suffix}",
            "file_path": f"src/entry_{suffix}.py",
            "symbol_name": f"entry_{suffix}",
            "start_line": 1,
            "end_line": 2,
            "chunk_type": "code",
            "content": f"def entry_{suffix}():\n    return helper_{suffix}()\n",
        },
        {
            "chunk_id": f"helper-chunk-{suffix}",
            "repo_id": repo_id,
            "commit_sha": commit_sha,
            "blob_sha": f"helper-blob-{suffix}",
            "file_path": f"src/helper_{suffix}.py",
            "symbol_name": f"helper_{suffix}",
            "start_line": 1,
            "end_line": 2,
            "chunk_type": "code",
            "content": f"def helper_{suffix}():\n    return 42\n",
        },
    ]
    symbols = [
        {
            "symbol_id": entry_symbol_id,
            "repo_id": repo_id,
            "commit_sha": commit_sha,
            "blob_sha": f"entry-blob-{suffix}",
            "file_path": f"src/entry_{suffix}.py",
            "symbol_name": f"entry_{suffix}",
            "qualified_name": f"entry_{suffix}",
            "symbol_type": "function",
            "start_line": 1,
            "end_line": 2,
        },
        {
            "symbol_id": helper_symbol_id,
            "repo_id": repo_id,
            "commit_sha": commit_sha,
            "blob_sha": f"helper-blob-{suffix}",
            "file_path": f"src/helper_{suffix}.py",
            "symbol_name": f"helper_{suffix}",
            "qualified_name": f"helper_{suffix}",
            "symbol_type": "function",
            "start_line": 1,
            "end_line": 2,
        },
    ]
    relationships = [
        {
            "relationship_id": f"relationship-{suffix}",
            "repo_id": repo_id,
            "commit_sha": commit_sha,
            "source_symbol_id": entry_symbol_id,
            "target_symbol_id": helper_symbol_id,
            "relationship_type": "calls",
            "confidence": "resolved",
        }
    ]

    for filename, records in (
        ("chunks.jsonl", chunks),
        ("symbols.jsonl", symbols),
        ("relationships.jsonl", relationships),
    ):
        (directory / filename).write_text(
            "".join(json.dumps(record) + "\n" for record in records),
            encoding="utf-8",
        )
    return chunks


class FakeLLM:
    def __init__(self):
        self.messages = []

    def generate(self, messages):
        self.messages = messages
        return "The selected entry calls its helper in src/entry_selected.py:1-2 [C1]."


def test_chat_uses_selected_jsonl_bundle_for_keyword_vector_and_graph(
    tmp_path,
    monkeypatch,
):
    first_dir = tmp_path / "first"
    selected_dir = tmp_path / "selected"
    _write_dataset(first_dir, "first")
    selected_chunks = _write_dataset(selected_dir, "selected")
    monkeypatch.setattr(settings, "data_dir", selected_dir)

    loaded = load_mock_data(repo_id="same-repository")
    assert {chunk["chunk_id"] for chunk in loaded["chunks"]} == {
        "entry-chunk-selected",
        "helper-chunk-selected",
    }
    vector_calls = []

    def selected_vector_search(query, limit=5, repo_id=None):
        vector_calls.append(repo_id)
        chunks = load_mock_data(repo_id=repo_id)["chunks"]
        return [
            {
                "content": chunk["content"],
                "metadata": {
                    key: chunk.get(key)
                    for key in (
                        "chunk_id",
                        "repo_id",
                        "commit_sha",
                        "blob_sha",
                        "file_path",
                        "symbol_name",
                        "start_line",
                        "end_line",
                        "chunk_type",
                    )
                },
            }
            for chunk in chunks
            if "entry_selected" in chunk["content"]
        ][:limit]

    monkeypatch.setattr(
        "app.retrieval.hybrid_search.vector_search",
        selected_vector_search,
    )
    llm = FakeLLM()
    pipeline = RagPipeline(
        llm=llm,
        search_fn=lambda query, limit=5, repo_id=None: hybrid_search(
            query,
            limit=limit,
            repo_id=repo_id,
        ),
        rerank_fn=lambda query, results, limit=5: results[:limit],
    )
    monkeypatch.setattr(chat_api, "get_rag_pipeline", lambda: pipeline)
    monkeypatch.setattr(
        chat_api,
        "conversation_store",
        ConversationStore(db_path=tmp_path / "conversations.db"),
    )

    response = TestClient(app).post(
        "/api/chat",
        json={
            "repo_id": "same-repository",
            "query": "Where is entry_selected implemented?",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["citations"][0]["chunk_id"] == selected_chunks[0]["chunk_id"]
    assert payload["citations"][0]["file_path"] == "src/entry_selected.py"
    assert payload["validation"]["valid"] is True
    assert vector_calls == ["same-repository"]
    assert "helper_selected" in "\n".join(str(message.content) for message in llm.messages)
