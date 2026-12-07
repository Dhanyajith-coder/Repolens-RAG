from app.graph.graph_retrieval import graph_assisted_retrieval


def test_graph_assisted_retrieval():
    results = graph_assisted_retrieval("symbol_001", depth=2, repo_id="repo_123")

    assert len(results) == 4

    names = [result["symbol_name"] for result in results]
    assert "authenticate" in names
    assert "create_session" in names
    assert "find_user" in names
    assert "verify_password" in names
