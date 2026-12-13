from app.config import settings
from app.retrieval.hybrid_search import hybrid_search


def test_hybrid_search(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "chroma_persist_dir", tmp_path)
    results = hybrid_search("login authenticate user", repo_id="repo_123")

    assert len(results) > 0
    assert "rrf_score" in results[0]
    assert "start_line" in results[0]
    assert "end_line" in results[0]
    assert all(r["repo_id"] == "repo_123" for r in results)


def test_hybrid_search_drops_localization_and_foreign_chunks_when_source_exists(monkeypatch):
    from app.retrieval import hybrid_search as module

    records = [
        {"chunk_id": "translation", "repo_id": "repo_123", "file_path": "docs/_locale/pt_BR/api.po", "content": "route registration translated", "start_line": 1, "end_line": 2},
        {"chunk_id": "implementation", "repo_id": "repo_123", "file_path": "bottle.py", "content": "def route(path): return router.add(path)", "start_line": 10, "end_line": 11},
        {"chunk_id": "foreign", "repo_id": "another/repo", "file_path": "src/route.py", "content": "def route(): pass", "start_line": 1, "end_line": 2},
    ]
    monkeypatch.setattr(module, "keyword_search", lambda *args, **kwargs: records)
    monkeypatch.setattr(module, "vector_search", lambda *args, **kwargs: [])

    results = module.hybrid_search("How is route registered?", repo_id="repo_123")

    assert [item["chunk_id"] for item in results] == ["implementation"]


def test_hybrid_search_uses_keyword_results_when_vector_search_fails(monkeypatch):
    from app.retrieval import hybrid_search as module

    record = {
        "chunk_id": "keyword-only",
        "repo_id": "repo_123",
        "file_path": "src/main.py",
        "content": "def main(): return True",
        "start_line": 1,
        "end_line": 1,
    }
    monkeypatch.setattr(module, "keyword_search", lambda *args, **kwargs: [record])

    def fail_vector(*args, **kwargs):
        raise RuntimeError("local embedding model unavailable")

    monkeypatch.setattr(module, "vector_search", fail_vector)

    results = module.hybrid_search("main entry point", repo_id="repo_123")

    assert [item["chunk_id"] for item in results] == ["keyword-only"]
    assert results[0]["repo_id"] == "repo_123"
