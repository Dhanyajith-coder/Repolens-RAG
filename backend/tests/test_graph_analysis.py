import pytest

from app.errors import RepositoryNotFoundError, SymbolNotFoundError
from app.graph.graph_analysis import (
    analyze_change_impact,
    explore_dependencies,
    get_architecture_graph,
)


def test_get_architecture_graph():
    graph_data = get_architecture_graph("repo_123")

    assert graph_data["repo_id"] == "repo_123"
    assert graph_data["stats"]["symbol_count"] == 7
    assert graph_data["stats"]["relationship_count"] == 6
    assert len(graph_data["nodes"]) == 7
    assert len(graph_data["edges"]) == 6
    assert "position" in graph_data["nodes"][0]
    assert "data" in graph_data["nodes"][0]


def test_explore_dependencies_both_directions():
    deps = explore_dependencies("repo_123", "symbol_002", depth=1, direction="both")

    assert deps["symbol"]["symbol_name"] == "authenticate"
    upstream_names = [item["symbol_name"] for item in deps["upstream"]]
    downstream_names = [item["symbol_name"] for item in deps["downstream"]]
    assert "login" in upstream_names
    assert "find_user" in downstream_names
    assert "verify_password" in downstream_names


def test_analyze_change_impact():
    impact = analyze_change_impact("repo_123", "symbol_003", depth=3)

    assert impact["target_symbol"]["symbol_name"] == "find_user"
    impacted_names = [item["symbol_name"] for item in impact["impacted_symbols"]]
    assert "authenticate" in impacted_names
    assert "create_session" in impacted_names
    assert "login" in impacted_names
    assert impact["direct_count"] == 2
    assert impact["transitive_count"] == 1
    assert "src/auth.py" in impact["affected_files"]
    assert impact["risk_level"] in {"medium", "high"}


def test_graph_analysis_errors():
    with pytest.raises(RepositoryNotFoundError):
        get_architecture_graph("unknown_repo")

    with pytest.raises(SymbolNotFoundError):
        analyze_change_impact("repo_123", "symbol_999")
