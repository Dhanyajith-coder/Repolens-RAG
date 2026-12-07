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


def test_unresolved_relationship_does_not_create_null_node_or_edge(monkeypatch):
    data = {
        "symbols": [
            {"symbol_id": "source", "file_path": "src/source.py"},
        ],
        "relationships": [
            {
                "source_symbol_id": "source",
                "target_symbol_id": None,
                "relationship_type": "calls",
                "confidence": "unresolved",
            }
        ],
    }
    monkeypatch.setattr("app.graph.graph_builder.load_mock_data", lambda **kwargs: data)

    graph = build_code_graph(repo_id="repo_123")

    assert set(graph.nodes) == {"source"}
    assert None not in graph
    assert graph.number_of_edges() == 0


def test_unresolved_relationship_does_not_remove_valid_edges(monkeypatch):
    data = {
        "symbols": [
            {"symbol_id": "source", "file_path": "src/source.py"},
            {"symbol_id": "target", "file_path": "src/target.py"},
        ],
        "relationships": [
            {
                "source_symbol_id": "source",
                "target_symbol_id": "target",
                "relationship_type": "calls",
                "confidence": "resolved",
            },
            {
                "source_symbol_id": "source",
                "target_symbol_id": None,
                "relationship_type": "references",
                "confidence": "unresolved",
            },
        ],
    }
    monkeypatch.setattr("app.graph.graph_builder.load_mock_data", lambda **kwargs: data)

    graph = build_code_graph(repo_id="repo_123")

    assert None not in graph
    assert graph.number_of_edges() == 1
    assert graph["source"]["target"]["relationship_type"] == "calls"
    assert graph["source"]["target"]["confidence"] == "resolved"
