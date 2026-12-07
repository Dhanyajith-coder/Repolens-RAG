from typing import Any, Dict, List, Optional

import networkx as nx

from app.graph.graph_builder import build_code_graph


def graph_assisted_retrieval(
    symbol_id: str, depth: int = 1, repo_id: Optional[str] = None
) -> List[Dict[str, Any]]:
    """Retrieve related code symbols up to `depth` hops using the dependency graph."""
    if depth < 1:
        return []

    graph = build_code_graph(repo_id=repo_id)

    if symbol_id not in graph:
        return []

    connected_nodes = nx.single_source_shortest_path_length(
        graph, symbol_id, cutoff=depth
    )

    related_symbols: List[Dict[str, Any]] = []
    for node_id, distance in connected_nodes.items():
        if node_id == symbol_id:
            continue
        symbol = graph.nodes[node_id]
        related_symbols.append(
            {
                "symbol_id": node_id,
                "repo_id": symbol.get("repo_id", ""),
                "symbol_name": symbol["symbol_name"],
                "qualified_name": symbol.get("qualified_name", ""),
                "symbol_type": symbol["symbol_type"],
                "file_path": symbol["file_path"],
                "start_line": symbol["start_line"],
                "end_line": symbol["end_line"],
                "distance": distance,
            }
        )

    return related_symbols
