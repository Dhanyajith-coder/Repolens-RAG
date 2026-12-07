from app.retrieval.keyword_search import keyword_search


def test_keyword_search():
    results = keyword_search("login")

    assert len(results) > 0
    chunk_ids = [r["chunk_id"] for r in results]
    assert "chunk_001" in chunk_ids
    assert results[0]["chunk_type"] in {"code", "doc", "config"}


def test_keyword_search_natural_language_and_repo_filter():
    results = keyword_search("How does login work?", repo_id="repo_123")
    assert len(results) > 0
    assert all(r["repo_id"] == "repo_123" for r in results)

    order_results = keyword_search("payment stripe", repo_id="repo_456")
    assert len(order_results) > 0
    assert all(r["repo_id"] == "repo_456" for r in order_results)
