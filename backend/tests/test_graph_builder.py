from app.graph.graph_builder import build_code_graph, get_related_symbols


def test_graph_builder():
    graph = build_code_graph(repo_id="repo_123")

    assert graph.number_of_nodes() == 7
    assert graph.number_of_edges() == 6


def test_related_symbols():
    related = get_related_symbols("symbol_001", repo_id="repo_123")

    names = [item["symbol_name"] for item in related]
    assert "authenticate" in names
    assert "create_session" in names
    assert related[0]["relationship_type"] == "calls"
    assert related[0]["confidence"] == "resolved"
