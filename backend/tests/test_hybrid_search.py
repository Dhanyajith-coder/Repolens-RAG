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
