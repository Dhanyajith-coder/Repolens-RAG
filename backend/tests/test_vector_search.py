from app.retrieval.vector_search import create_vector_database, vector_search


def test_vector_search():
    create_vector_database(force_refresh=True)
    results = vector_search(
        "How does the login function authenticate a user?",
        repo_id="repo_123",
    )

    assert len(results) > 0
    assert all(r["metadata"]["repo_id"] == "repo_123" for r in results)
    assert "chunk_id" in results[0]["metadata"]
    assert "start_line" in results[0]["metadata"]
