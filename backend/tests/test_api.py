
from fastapi.testclient import TestClient

from app.api import chat as chat_api
from app.main import app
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


def test_chat_and_sse_streaming(monkeypatch):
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

    with client.stream(
        "POST",
        "/api/chat/stream",
        json={
            "repo_id": "repo_123",
            "query": "How does login work?",
        },
    ) as stream_resp:
        assert stream_resp.status_code == 200

        raw_text = "".join(stream_resp.iter_text())

        assert "event: metadata" in raw_text
        assert "event: token" in raw_text
        assert "event: done" in raw_text
        assert "authenticate [C1]." in raw_text


def test_repository_error_is_logged(caplog):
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
