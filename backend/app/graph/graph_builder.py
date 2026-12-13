from typing import Any, Dict, List, Optional

import networkx as nx

from app.retrieval.data_loader import load_mock_data


def build_code_graph(repo_id: Optional[str] = None) -> nx.DiGraph:
    """Build a directed code dependency graph using NetworkX from Team 1 schema."""
    data = load_mock_data(repo_id=repo_id)

    # Keep one edge per indexed relationship. A DiGraph silently overwrote
    # distinct calls/references (or other relationship types) for the same
    # source and target symbols.
    graph = nx.MultiDiGraph()

    for symbol in data["symbols"]:
        symbol_name = symbol.get("symbol_name") or symbol.get("name", "")
        symbol_type = symbol.get("symbol_type") or symbol.get("type", "function")
        graph.add_node(
            symbol["symbol_id"],
            symbol_id=symbol["symbol_id"],
            repo_id=symbol.get("repo_id", ""),
            commit_sha=symbol.get("commit_sha", ""),
            blob_sha=symbol.get("blob_sha", ""),
            file_path=symbol["file_path"],
            symbol_name=symbol_name,
            qualified_name=symbol.get("qualified_name", symbol_name),
            symbol_type=symbol_type,
            start_line=int(symbol.get("start_line", 0)),
            end_line=int(symbol.get("end_line", 0)),
        )

    for relationship in data["relationships"]:
        target_symbol_id = relationship["target_symbol_id"]
        if target_symbol_id is None:
            continue

        rel_type = relationship.get("relationship_type") or relationship.get(
            "relationship", "references"
        )
        graph.add_edge(
            relationship["source_symbol_id"],
            target_symbol_id,
            key=relationship.get("relationship_id") or f"relationship_{len(graph.edges)}",
            relationship_id=relationship.get("relationship_id", ""),
            repo_id=relationship.get("repo_id", ""),
            commit_sha=relationship.get("commit_sha", ""),
            relationship_type=rel_type,
            confidence=relationship.get("confidence", "resolved"),
        )

    return graph


def get_related_symbols(
    symbol_id: str, repo_id: Optional[str] = None
) -> List[Dict[str, Any]]:
    """Find symbols directly depended on by a given symbol."""
    graph = build_code_graph(repo_id=repo_id)

    if symbol_id not in graph:
        return []

    related: List[Dict[str, Any]] = []
    for _, neighbor, edge_data in graph.out_edges(symbol_id, data=True):
        node_data = graph.nodes[neighbor]
        related.append(
            {
                "symbol_id": neighbor,
                "symbol_name": node_data["symbol_name"],
                "qualified_name": node_data.get("qualified_name", ""),
                "symbol_type": node_data["symbol_type"],
                "file_path": node_data["file_path"],
                "relationship_type": edge_data["relationship_type"],
                "confidence": edge_data.get("confidence", "resolved"),
            }
        )

    return related
