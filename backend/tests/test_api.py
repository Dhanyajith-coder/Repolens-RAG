
import asyncio
import hashlib
import json

import pytest

from fastapi.testclient import TestClient

from app.api.chat import ChatRequest
from app.api import chat as chat_api
from app.api import graph as graph_api
from app.api import repos as repos_api
from app.main import app
from app.services.conversation_store import ConversationStore
from app.services.rag_pipeline import RagPipeline


def test_chat_request_bounds_graph_hop_depth():
    assert ChatRequest(repo_id="repo", query="question").graph_hop_depth == 2
    for depth in (0, 4):
        with pytest.raises(ValueError):
            ChatRequest(repo_id="repo", query="question", graph_hop_depth=depth)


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
        return "Login accepts username and password at src/auth.py:1-8 [C1]."

    async def astream(self, messages):
        for piece in ["Login accepts ", "username and ", "password at src/auth.py:1-8 [C1]."]:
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
    assert body["source_available"] is False
    assert body["total_lines"] is None

    missing = client.get(
        "/api/repos/repo_123/file",
        params={"path": "missing.py"},
    )
    assert missing.status_code == 404


def test_code_viewer_does_not_pad_chunk_text_to_declared_line_range():
    response = client.get(
        "/api/repos/repo_123/file",
        params={"path": "src/user.py"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source_available"] is False
    assert body["total_lines"] is None
    assert body["chunks"][0]["start_line"] == 1
    assert body["chunks"][0]["end_line"] == 6
    assert len(body["content"].splitlines()) == 3


def test_code_viewer_fetches_commit_pinned_source_and_verifies_chunk_lines(monkeypatch):
    repo_id = "test-org/test-repo"
    commit_sha = "a" * 40
    source = b"def alpha():\n    return 1\n\ndef beta():\n    return 2\n"
    blob_sha = hashlib.sha1(
        b"blob " + str(len(source)).encode("ascii") + b"\0" + source
    ).hexdigest()
    chunks = [
        {
            "chunk_id": "chunk-alpha",
            "repo_id": repo_id,
            "commit_sha": commit_sha,
            "blob_sha": blob_sha,
            "file_path": "src/service.py",
            "start_line": 1,
            "end_line": 2,
            "content": "def alpha():\n    return 1\n",
        },
        {
            "chunk_id": "chunk-beta",
            "repo_id": repo_id,
            "commit_sha": commit_sha,
            "blob_sha": blob_sha,
            "file_path": "src/service.py",
            "start_line": 4,
            "end_line": 5,
            "content": "def beta():\n    return 2\n",
        },
    ]
    monkeypatch.setattr(
        repos_api,
        "list_repositories",
        lambda: [{"repo_id": repo_id}],
    )
    monkeypatch.setattr(
        repos_api,
        "load_mock_data",
        lambda repo_id=None: {"chunks": chunks, "symbols": [], "relationships": []},
    )
    requested_urls = []

    class Response:
        content = source

        @staticmethod
        def raise_for_status():
            return None

    monkeypatch.setattr(
        repos_api.httpx,
        "get",
        lambda url, **kwargs: requested_urls.append((url, kwargs)) or Response(),
    )

    response = client.get(
        f"/api/repos/{repo_id}/file",
        params={"path": "src/service.py"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source_available"] is True
    assert body["total_lines"] == 5
    assert body["content"] == source.decode("utf-8")
    assert [chunk["source_lines_match"] for chunk in body["chunks"]] == [True, True]
    assert requested_urls == [
        (
            f"https://raw.githubusercontent.com/{repo_id}/{commit_sha}/src/service.py",
            {"timeout": 5.0, "follow_redirects": False},
        )
    ]


def test_code_viewer_rejects_source_when_git_blob_hash_does_not_match(monkeypatch):
    repo_id = "test-org/test-repo"
    chunks = [{
        "chunk_id": "chunk-alpha",
        "repo_id": repo_id,
        "commit_sha": "a" * 40,
        "blob_sha": "b" * 40,
        "file_path": "src/service.py",
        "start_line": 1,
        "end_line": 1,
        "content": "def alpha(): pass",
    }]
    monkeypatch.setattr(
        repos_api,
        "list_repositories",
        lambda: [{"repo_id": repo_id}],
    )
    monkeypatch.setattr(
        repos_api,
        "load_mock_data",
        lambda repo_id=None: {"chunks": chunks, "symbols": [], "relationships": []},
    )

    class Response:
        content = b"different source\n"

        @staticmethod
        def raise_for_status():
            return None

    monkeypatch.setattr(repos_api.httpx, "get", lambda *args, **kwargs: Response())
    response = client.get(
        f"/api/repos/{repo_id}/file",
        params={"path": "src/service.py"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source_available"] is False
    assert body["total_lines"] is None
    assert body["chunks"][0]["content"] == "def alpha(): pass"
    assert "source_lines_match" not in body["chunks"][0]


def test_code_viewer_marks_chunk_unverified_when_recorded_lines_do_not_match(monkeypatch):
    repo_id = "test-org/test-repo"
    commit_sha = "a" * 40
    source = b"def alpha(): pass\n"
    blob_sha = hashlib.sha1(
        b"blob " + str(len(source)).encode("ascii") + b"\0" + source
    ).hexdigest()
    chunks = [{
        "chunk_id": "chunk-alpha",
        "repo_id": repo_id,
        "commit_sha": commit_sha,
        "blob_sha": blob_sha,
        "file_path": "src/service.py",
        "start_line": 2,
        "end_line": 2,
        "content": "def alpha(): pass",
    }]
    monkeypatch.setattr(
        repos_api,
        "list_repositories",
        lambda: [{"repo_id": repo_id}],
    )
    monkeypatch.setattr(
        repos_api,
        "load_mock_data",
        lambda repo_id=None: {"chunks": chunks, "symbols": [], "relationships": []},
    )

    class Response:
        content = source

        @staticmethod
        def raise_for_status():
            return None

    monkeypatch.setattr(repos_api.httpx, "get", lambda *args, **kwargs: Response())
    response = client.get(
        f"/api/repos/{repo_id}/file",
        params={"path": "src/service.py"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source_available"] is True
    assert body["chunks"][0]["source_lines_match"] is False


def test_code_viewer_verifies_ast_chunk_after_ignoring_whitespace_edges(monkeypatch):
    repo_id = "test-org/test-repo"
    commit_sha = "a" * 40
    source = b"class Flask:\n    def wsgi_app(self):\n        return self.app\n\n    def next_method(self):\n        pass\n"
    blob_sha = hashlib.sha1(
        b"blob " + str(len(source)).encode("ascii") + b"\0" + source
    ).hexdigest()
    chunks = [{
        "chunk_id": "chunk-wsgi",
        "repo_id": repo_id,
        "commit_sha": commit_sha,
        "blob_sha": blob_sha,
        "file_path": "src/flask/app.py",
        "start_line": 2,
        "end_line": 6,
        "content": "def wsgi_app(self):\n        return self.app\n\n    ",
    }]
    monkeypatch.setattr(repos_api, "list_repositories", lambda: [{"repo_id": repo_id}])
    monkeypatch.setattr(
        repos_api,
        "load_mock_data",
        lambda repo_id=None: {"chunks": chunks, "symbols": [], "relationships": []},
    )

    class Response:
        content = source

        @staticmethod
        def raise_for_status():
            return None

    monkeypatch.setattr(repos_api.httpx, "get", lambda *args, **kwargs: Response())
    response = client.get(
        f"/api/repos/{repo_id}/file", params={"path": "src/flask/app.py"}
    )

    assert response.status_code == 200
    assert response.json()["chunks"][0]["source_lines_match"] is True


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


def test_repository_and_graph_routes_accept_owner_repository_id(monkeypatch):
    repo_id = "Dhanyajith-coder/Repolens-RAG"
    symbol_id = "symbol_actual_repo"
    file_path = "src/example.py"
    data = {
        "chunks": [
            {
                "chunk_id": "chunk_actual_repo",
                "repo_id": repo_id,
                "file_path": file_path,
                "symbol_name": "entry",
                "start_line": 1,
                "end_line": 2,
                "content": "def entry():\n    return True",
            }
        ],
        "symbols": [
            {
                "symbol_id": symbol_id,
                "repo_id": repo_id,
                "file_path": file_path,
                "symbol_name": "entry",
                "symbol_type": "function",
                "start_line": 1,
                "end_line": 2,
            }
        ],
        "relationships": [],
    }

    monkeypatch.setattr(
        repos_api,
        "list_repositories",
        lambda: [{"repo_id": repo_id}],
    )
    monkeypatch.setattr(repos_api, "load_mock_data", lambda repo_id: data)
    monkeypatch.setattr(
        graph_api,
        "get_architecture_graph",
        lambda repo_id: {"repo_id": repo_id, "nodes": [], "edges": []},
    )
    monkeypatch.setattr(
        graph_api,
        "explore_dependencies",
        lambda repo_id, symbol_id, depth, direction: {
            "repo_id": repo_id,
            "symbol": {"symbol_id": symbol_id},
        },
    )
    monkeypatch.setattr(
        graph_api,
        "analyze_change_impact",
        lambda repo_id, symbol_id, depth: {
            "repo_id": repo_id,
            "target_symbol": {"symbol_id": symbol_id},
        },
    )

    repo_path = f"/api/repos/{repo_id}"
    files_resp = client.get(f"{repo_path}/files")
    assert files_resp.status_code == 200
    assert files_resp.json()["repo_id"] == repo_id
    assert files_resp.json()["files"][0]["file_path"] == file_path

    file_resp = client.get(
        f"{repo_path}/file",
        params={"path": file_path},
    )
    assert file_resp.status_code == 200
    assert file_resp.json()["repo_id"] == repo_id
    assert "def entry" in file_resp.json()["content"]

    graph_resp = client.get(f"{repo_path}/graph")
    assert graph_resp.status_code == 200
    assert graph_resp.json()["repo_id"] == repo_id

    deps_resp = client.get(
        f"{repo_path}/symbols/{symbol_id}/dependencies",
    )
    assert deps_resp.status_code == 200
    assert deps_resp.json()["repo_id"] == repo_id
    assert deps_resp.json()["symbol"]["symbol_id"] == symbol_id

    impact_resp = client.get(
        f"{repo_path}/symbols/{symbol_id}/impact",
    )
    assert impact_resp.status_code == 200
    assert impact_resp.json()["repo_id"] == repo_id
    assert impact_resp.json()["target_symbol"]["symbol_id"] == symbol_id


def test_chat_and_sse_streaming(monkeypatch, tmp_path):
    store = ConversationStore(db_path=tmp_path / "conversations.db")
    monkeypatch.setattr(chat_api, "conversation_store", store)
    original_run_in_threadpool = chat_api.run_in_threadpool
    pooled_functions = []

    async def observe_threadpool(function, *args, **kwargs):
        pooled_functions.append(function)
        return await original_run_in_threadpool(function, *args, **kwargs)

    monkeypatch.setattr(chat_api, "run_in_threadpool", observe_threadpool)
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
        assert "src/auth.py:1-8 [C1]." in raw_text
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
    assert chat_api.prepare_conversation in pooled_functions
    assert stub_pipeline.prepare in pooled_functions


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
