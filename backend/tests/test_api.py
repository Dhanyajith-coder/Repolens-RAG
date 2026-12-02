
import asyncio
import json

from fastapi.testclient import TestClient

from app.api.chat import ChatRequest
from app.api import chat as chat_api
from app.main import app
from app.services.conversation_store import ConversationStore
from app.services.rag_pipeline import RagPipeline


class StubLLM:
    def status(self, force=False):
        return {
            "reachable": True,
            "model": "qwen2.5-coder:1.5b",
            "base_url": "http://localhost:11434",
            "models": ["qwen2.5-coder:1.5b"],
            "model_ready": True,
            "detail": "",
        }

    def generate(self, messages):
        if any("Rewrite the latest user question" in message.content for message in messages):
            return "How does login work?"
        return "Login validates credentials and calls authenticate [C1] at src/auth.py:1-8."

    async def astream(self, messages):
        for piece in ["Login ", "calls ", "authenticate [C1]."]:
            yield piece


def _stub_search(query, limit=5, repo_id=None):
    return [
        {
            "chunk_id": "chunk_001",
            "repo_id": repo_id or "repo_123",
            "file_path": "src/auth.py",
            "symbol_name": "login",
            "start_line": 1,
            "end_line": 8,
            "chunk_type": "code",
            "content": (
                "def login(username: str, password: str) -> dict:\n"
                "    return {}"
            ),
        }
    ]


def _stub_rerank(query, results, limit=5):
    return results[:limit]


client = TestClient(app)


def _event_data(body, event):
    lines = body.splitlines()
    for index, line in enumerate(lines):
        if line.strip() == f"event: {event}":
            data_line = lines[index + 1].strip()
            assert data_line.startswith("data:")
            return json.loads(data_line[len("data:"):].strip())
    raise AssertionError(f"SSE event {event!r} was not emitted")


def test_root_and_health():
    home = client.get("/")
    assert home.status_code == 200
    assert home.json()["status"] == "Running successfully"

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"
    assert "ollama" in health.json()


def test_repositories_and_code_viewer_endpoints():
    repos_resp = client.get("/api/repos")
    assert repos_resp.status_code == 200

    repo_ids = [
        r["repo_id"]
        for r in repos_resp.json()["repositories"]
    ]
    assert "repo_123" in repo_ids
    assert "repo_456" in repo_ids

    files_resp = client.get("/api/repos/repo_123/files")
    assert files_resp.status_code == 200

    paths = [
        f["file_path"]
        for f in files_resp.json()["files"]
    ]
    assert "src/auth.py" in paths

    file_resp = client.get(
        "/api/repos/repo_123/file",
        params={"path": "src/auth.py"},
    )
    assert file_resp.status_code == 200

    body = file_resp.json()
    assert body["file_path"] == "src/auth.py"
    assert "def login" in body["content"]
    assert len(body["chunks"]) >= 1

    missing = client.get(
        "/api/repos/repo_123/file",
        params={"path": "missing.py"},
    )
    assert missing.status_code == 404


def test_graph_endpoints():
    graph_resp = client.get("/api/repos/repo_123/graph")
    assert graph_resp.status_code == 200
    assert graph_resp.json()["stats"]["symbol_count"] == 7

    deps_resp = client.get(
        "/api/repos/repo_123/symbols/symbol_002/dependencies?depth=1"
    )
    assert deps_resp.status_code == 200
    assert deps_resp.json()["symbol"]["symbol_name"] == "authenticate"

    impact_resp = client.get(
        "/api/repos/repo_123/symbols/symbol_003/impact?depth=3"
    )
    assert impact_resp.status_code == 200
    assert impact_resp.json()["impacted_count"] == 3


def test_chat_and_sse_streaming(monkeypatch, tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    monkeypatch.setattr(chat_api, "conversation_store", store)
    stub_pipeline = RagPipeline(
        llm=StubLLM(),
        search_fn=_stub_search,
        rerank_fn=_stub_rerank,
    )
    monkeypatch.setattr(
        chat_api,
        "get_rag_pipeline",
        lambda: stub_pipeline,
    )

    chat_resp = client.post(
        "/api/chat",
        json={
            "repo_id": "repo_123",
            "query": "How does login work?",
        },
    )

    assert chat_resp.status_code == 200

    data = chat_resp.json()
    assert "[C1]" in data["answer"]
    assert data["validation"]["valid"] is True
    assert len(data["citations"]) == 1
    assert data["conversation_id"]
    assert data["condensed_query"] == "How does login work?"
    assert data["query"] == "How does login work?"
    assert set(data) == {
        "repo_id",
        "query",
        "condensed_query",
        "answer",
        "citations",
        "validation",
        "budget",
        "conversation_id",
    }
    assert store.get_history(data["conversation_id"], "repo_123") == [
        {"role": "user", "content": "How does login work?"},
        {"role": "assistant", "content": data["answer"]},
    ]

    stream_conversation_id = "stream-conversation"
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={
            "repo_id": "repo_123",
            "query": "How does login work?",
            "conversation_id": stream_conversation_id,
            "history": [
                {"role": "user", "content": "Where is authentication?"},
                {"role": "assistant", "content": "In src/auth.py."},
            ],
        },
    ) as stream_resp:
        assert stream_resp.status_code == 200

        raw_text = "".join(stream_resp.iter_text())

        assert "event: metadata" in raw_text
        assert "event: token" in raw_text
        assert "event: done" in raw_text
        assert "authenticate [C1]." in raw_text
        assert "[C1]" in raw_text

    stream_history = store.get_history(stream_conversation_id, "repo_123")
    assert [item["role"] for item in stream_history] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert stream_history[0]["content"] == "Where is authentication?"
    assert "[C1]" in stream_history[-1]["content"]


def test_chat_reuses_conversation_but_isolates_other_repositories(monkeypatch, tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    monkeypatch.setattr(chat_api, "conversation_store", store)
    seen_messages = []
    searched_queries = []

    class MultiTurnLLM(StubLLM):
        def generate(self, messages):
            seen_messages.append(messages)
            if "Rewrite the latest user question" in messages[0].content:
                return "Explain login in src/auth.py"
            return "The retrieved login function calls authenticate [C1]."

    def search(query, limit=5, repo_id=None):
        searched_queries.append((query, repo_id))
        return _stub_search(query, limit=limit, repo_id=repo_id)

    pipeline = RagPipeline(
        llm=MultiTurnLLM(),
        search_fn=search,
        rerank_fn=_stub_rerank,
    )
    monkeypatch.setattr(chat_api, "get_rag_pipeline", lambda: pipeline)
    conversation_id = "same-id"

    first = client.post(
        "/api/chat",
        json={
            "repo_id": "repo_123",
            "query": "Where is login defined?",
            "conversation_id": conversation_id,
        },
    )
    follow_up = client.post(
        "/api/chat",
        json={
            "repo_id": "repo_123",
            "query": "Where is it called?",
            "conversation_id": conversation_id,
        },
    )
    other_repo = client.post(
        "/api/chat",
        json={
            "repo_id": "repo_456",
            "query": "Where is it called?",
            "conversation_id": conversation_id,
        },
    )

    assert first.status_code == follow_up.status_code == other_repo.status_code == 200
    assert follow_up.json()["query"] == "Where is it called?"
    assert follow_up.json()["condensed_query"] == "Explain login in src/auth.py"
    assert searched_queries[1] == ("Explain login in src/auth.py", "repo_123")
    assert searched_queries[2] == ("Where is it called?", "repo_456")
    assert "Where is login defined?" not in str(seen_messages[-1])
    assert store.get_history(conversation_id, "repo_456") == [
        {"role": "user", "content": "Where is it called?"},
        {
            "role": "assistant",
            "content": other_repo.json()["answer"],
        },
    ]


def test_stream_failure_does_not_save_partial_answer(monkeypatch, tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    monkeypatch.setattr(chat_api, "conversation_store", store)

    class FailingStreamLLM(StubLLM):
        async def astream(self, messages):
            yield "partial answer"
            raise RuntimeError("stream failed")

    pipeline = RagPipeline(
        llm=FailingStreamLLM(),
        search_fn=_stub_search,
        rerank_fn=_stub_rerank,
    )
    monkeypatch.setattr(chat_api, "get_rag_pipeline", lambda: pipeline)
    conversation_id = "failed-stream"

    with client.stream(
        "POST",
        "/api/chat/stream",
        json={
            "repo_id": "repo_123",
            "query": "How does login work?",
            "conversation_id": conversation_id,
        },
    ) as response:
        body = "".join(response.iter_text())

    assert "event: token" in body
    assert "partial answer" in body
    assert "event: error" in body
    assert _event_data(body, "error")["status_code"] == 500
    assert store.get_history(conversation_id, "repo_123") == []


def test_interrupted_stream_does_not_save_partial_answer(monkeypatch, tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    monkeypatch.setattr(chat_api, "conversation_store", store)
    pipeline = RagPipeline(
        llm=StubLLM(),
        search_fn=_stub_search,
        rerank_fn=_stub_rerank,
    )
    monkeypatch.setattr(chat_api, "get_rag_pipeline", lambda: pipeline)
    conversation_id = "interrupted-stream"

    async def consume_then_disconnect():
        response = await chat_api.chat_stream(
            ChatRequest(
                repo_id="repo_123",
                query="How does login work?",
                conversation_id=conversation_id,
            )
        )
        generator = response.body_iterator
        await generator.__anext__()
        await generator.__anext__()
        await generator.aclose()

    asyncio.run(consume_then_disconnect())

    assert store.get_history(conversation_id, "repo_123") == []


def test_stream_reports_persistence_failure(monkeypatch, tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    monkeypatch.setattr(chat_api, "conversation_store", store)

    def fail_persistence(*args):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(store, "add_turn", fail_persistence)
    pipeline = RagPipeline(
        llm=StubLLM(),
        search_fn=_stub_search,
        rerank_fn=_stub_rerank,
    )
    monkeypatch.setattr(chat_api, "get_rag_pipeline", lambda: pipeline)

    with client.stream(
        "POST",
        "/api/chat/stream",
        json={
            "repo_id": "repo_123",
            "query": "How does login work?",
            "conversation_id": "persistence-failure",
        },
    ) as response:
        body = "".join(response.iter_text())

    error = _event_data(body, "error")
    assert error["status_code"] == 500
    assert error["error"] == "database unavailable"
    assert "event: done" not in body


def test_chat_rejects_overlong_conversation_id(monkeypatch, tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    monkeypatch.setattr(chat_api, "conversation_store", store)
    response = client.post(
        "/api/chat",
        json={
            "repo_id": "repo_123",
            "query": "How does login work?",
            "conversation_id": "x" * 129,
        },
    )

    assert response.status_code == 422
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={
            "repo_id": "repo_123",
            "query": "How does login work?",
            "conversation_id": "x" * 129,
        },
    ) as stream_response:
        assert stream_response.status_code == 422


def test_repository_error_is_logged(caplog, monkeypatch, tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    monkeypatch.setattr(chat_api, "conversation_store", store)
    with caplog.at_level("WARNING", logger="app.main"):
        response = client.post(
            "/api/chat",
            json={
                "repo_id": "wrong_repo",
                "query": "Explain the login function.",
            },
        )

    assert response.status_code == 404
    assert response.json()["error_type"] == "RepositoryNotFoundError"
    assert "Repository 'wrong_repo' was not found" in caplog.text

    with client.stream(
        "POST",
        "/api/chat/stream",
        json={"repo_id": "wrong_repo", "query": "Explain login."},
    ) as stream_response:
        stream_body = "".join(stream_response.iter_text())

    assert stream_response.status_code == 200
    assert "event: error" in stream_body
    error = _event_data(stream_body, "error")
    assert error["status_code"] == response.status_code
    assert "Repository 'wrong_repo' was not found" in error["error"]
