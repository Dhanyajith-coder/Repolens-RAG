from collections import defaultdict
from typing import Any, Dict, List, Optional

import networkx as nx

from app.cache import metadata_cache
from app.errors import RepositoryNotFoundError, SymbolNotFoundError
from app.graph.graph_builder import build_code_graph
from app.retrieval.data_loader import list_repositories


def _ensure_repo_exists(repo_id: str) -> None:
    known = {item["repo_id"] for item in list_repositories()}
    if repo_id not in known:
        raise RepositoryNotFoundError(repo_id)


def _node_to_react_flow(
    symbol_id: str,
    attrs: Dict[str, Any],
    x: int,
    y: int,
    in_degree: int = 0,
    out_degree: int = 0,
    role: str = "default",
    hop_distance: Optional[int] = None,
) -> Dict[str, Any]:
    return {
        "id": symbol_id,
        "type": "default",
        "position": {"x": x, "y": y},
        "data": {
            "symbol_id": symbol_id,
            "label": attrs.get("symbol_name", symbol_id),
            "symbol_name": attrs.get("symbol_name", symbol_id),
            "qualified_name": attrs.get("qualified_name", ""),
            "symbol_type": attrs.get("symbol_type", "function"),
            "file_path": attrs.get("file_path", ""),
            "start_line": attrs.get("start_line", 0),
            "end_line": attrs.get("end_line", 0),
            "in_degree": in_degree,
            "out_degree": out_degree,
            "role": role,
            "hop_distance": hop_distance,
        },
    }


def _edge_to_react_flow(
    source: str, target: str, attrs: Dict[str, Any], idx: int
) -> Dict[str, Any]:
    rel_id = attrs.get("relationship_id") or f"edge_{idx}_{source}_{target}"
    rel_type = attrs.get("relationship_type", "references")
    confidence = attrs.get("confidence", "resolved")
    return {
        "id": rel_id,
        "source": source,
        "target": target,
        "label": rel_type,
        "animated": rel_type == "calls",
        "data": {
            "relationship_id": rel_id,
            "relationship_type": rel_type,
            "confidence": confidence,
        },
    }


def _layout_subgraph(
    graph: nx.MultiDiGraph,
    node_ids: List[str],
    roles: Optional[Dict[str, str]] = None,
    distances: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    """Build deterministic React Flow nodes and edges grouped cleanly by file."""
    roles = roles or {}
    distances = distances or {}

    by_file: Dict[str, List[str]] = defaultdict(list)
    for nid in node_ids:
        fp = graph.nodes[nid].get("file_path", "unknown")
        by_file[fp].append(nid)

    rf_nodes: List[Dict[str, Any]] = []
    for col_idx, file_path in enumerate(sorted(by_file.keys())):
        members = sorted(
            by_file[file_path],
            key=lambda nid: (
                graph.nodes[nid].get("start_line", 0),
                graph.nodes[nid].get("symbol_name", nid),
            ),
        )
        for row_idx, nid in enumerate(members):
            rf_nodes.append(
                _node_to_react_flow(
                    symbol_id=nid,
                    attrs=graph.nodes[nid],
                    x=col_idx * 280,
                    y=row_idx * 130,
                    in_degree=graph.in_degree(nid),
                    out_degree=graph.out_degree(nid),
                    role=roles.get(nid, "default"),
                    hop_distance=distances.get(nid),
                )
            )

    node_set = set(node_ids)
    rf_edges: List[Dict[str, Any]] = []
    for idx, (src, dst, attrs) in enumerate(graph.edges(data=True), start=1):
        if src in node_set and dst in node_set:
            rf_edges.append(_edge_to_react_flow(src, dst, attrs, idx))

    return {"nodes": rf_nodes, "edges": rf_edges}


def get_architecture_graph(repo_id: str) -> Dict[str, Any]:
    """Return full repository architecture graph formatted for React Flow."""
    cache_key = ("arch_graph", repo_id)
    cached = metadata_cache.get(cache_key)
    if cached is not None:
        return cached

    _ensure_repo_exists(repo_id)
    graph = build_code_graph(repo_id=repo_id)
    layout = _layout_subgraph(graph, list(graph.nodes()))

    files: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for node_id, attrs in graph.nodes(data=True):
        files[attrs.get("file_path", "unknown")].append(
            {
                "symbol_id": node_id,
                "symbol_name": attrs.get("symbol_name", ""),
                "qualified_name": attrs.get("qualified_name", ""),
                "symbol_type": attrs.get("symbol_type", ""),
                "start_line": attrs.get("start_line", 0),
                "end_line": attrs.get("end_line", 0),
            }
        )

    payload = {
        "repo_id": repo_id,
        "nodes": layout["nodes"],
        "edges": layout["edges"],
        "files": [
            {"file_path": fp, "symbols": sorted(syms, key=lambda s: s["start_line"])}
            for fp, syms in sorted(files.items())
        ],
        "stats": {
            "symbol_count": graph.number_of_nodes(),
            "relationship_count": graph.number_of_edges(),
            "file_count": len(files),
        },
    }
    metadata_cache.set(cache_key, payload)
    return payload


def _symbol_summary(graph: nx.MultiDiGraph, symbol_id: str, distance: int = 0) -> Dict[str, Any]:
    attrs = graph.nodes[symbol_id]
    return {
        "symbol_id": symbol_id,
        "symbol_name": attrs.get("symbol_name", ""),
        "qualified_name": attrs.get("qualified_name", ""),
        "symbol_type": attrs.get("symbol_type", ""),
        "file_path": attrs.get("file_path", ""),
        "start_line": attrs.get("start_line", 0),
        "end_line": attrs.get("end_line", 0),
        "distance": distance,
    }


def explore_dependencies(
    repo_id: str,
    symbol_id: str,
    depth: int = 1,
    direction: str = "both",
) -> Dict[str, Any]:
    """Explore upstream callers and downstream dependencies for a symbol."""
    _ensure_repo_exists(repo_id)
    graph = build_code_graph(repo_id=repo_id)

    if symbol_id not in graph:
        raise SymbolNotFoundError(symbol_id=symbol_id, repo_id=repo_id)

    safe_depth = max(1, min(depth, 5))
    downstream: List[Dict[str, Any]] = []
    upstream: List[Dict[str, Any]] = []
    roles: Dict[str, str] = {symbol_id: "focus"}
    distances: Dict[str, int] = {symbol_id: 0}

    if direction in ("downstream", "both"):
        lengths = nx.single_source_shortest_path_length(graph, symbol_id, cutoff=safe_depth)
        for nid, dist in lengths.items():
            if nid == symbol_id:
                continue
            downstream.append(_symbol_summary(graph, nid, distance=dist))
            roles.setdefault(nid, "downstream")
            distances.setdefault(nid, dist)

    if direction in ("upstream", "both"):
        rev_graph = graph.reverse(copy=False)
        lengths = nx.single_source_shortest_path_length(rev_graph, symbol_id, cutoff=safe_depth)
        for nid, dist in lengths.items():
            if nid == symbol_id:
                continue
            upstream.append(_symbol_summary(graph, nid, distance=dist))
            roles[nid] = "both" if nid in roles and roles[nid] == "downstream" else "upstream"
            distances.setdefault(nid, dist)

    subgraph_nodes = list(roles.keys())
    layout = _layout_subgraph(graph, subgraph_nodes, roles=roles, distances=distances)

    return {
        "repo_id": repo_id,
        "symbol": _symbol_summary(graph, symbol_id, distance=0),
        "depth": safe_depth,
        "direction": direction,
        "upstream": sorted(upstream, key=lambda s: (s["distance"], s["symbol_name"])),
        "downstream": sorted(downstream, key=lambda s: (s["distance"], s["symbol_name"])),
        "nodes": layout["nodes"],
        "edges": layout["edges"],
    }


def analyze_change_impact(
    repo_id: str,
    symbol_id: str,
    depth: int = 3,
) -> Dict[str, Any]:
    """
    Analyze which upstream symbols and files would be affected by changing `symbol_id`.
    """
    _ensure_repo_exists(repo_id)
    graph = build_code_graph(repo_id=repo_id)

    if symbol_id not in graph:
        raise SymbolNotFoundError(symbol_id=symbol_id, repo_id=repo_id)

    safe_depth = max(1, min(depth, 6))
    rev_graph = graph.reverse(copy=False)
    lengths = nx.single_source_shortest_path_length(rev_graph, symbol_id, cutoff=safe_depth)

    impacted_symbols: List[Dict[str, Any]] = []
    affected_files: set[str] = set()
    roles: Dict[str, str] = {symbol_id: "target"}
    distances: Dict[str, int] = {symbol_id: 0}

    for nid, dist in lengths.items():
        if nid == symbol_id:
            continue
        summary = _symbol_summary(graph, nid, distance=dist)
        summary["impact_type"] = "direct" if dist == 1 else "transitive"
        impacted_symbols.append(summary)
        if summary["file_path"]:
            affected_files.add(summary["file_path"])
        roles[nid] = "direct_impact" if dist == 1 else "transitive_impact"
        distances[nid] = dist

    impacted_symbols.sort(key=lambda item: (item["distance"], item["file_path"], item["symbol_name"]))
    total_nodes = max(1, graph.number_of_nodes() - 1)
    impact_ratio = len(impacted_symbols) / total_nodes

    if len(impacted_symbols) >= 4 or impact_ratio >= 0.5:
        risk_level = "high"
    elif len(impacted_symbols) >= 2 or impact_ratio >= 0.25:
        risk_level = "medium"
    else:
        risk_level = "low"

    layout = _layout_subgraph(graph, list(roles.keys()), roles=roles, distances=distances)

    return {
        "repo_id": repo_id,
        "target_symbol": _symbol_summary(graph, symbol_id, distance=0),
        "depth": safe_depth,
        "risk_level": risk_level,
        "impacted_count": len(impacted_symbols),
        "direct_count": sum(1 for s in impacted_symbols if s["impact_type"] == "direct"),
        "transitive_count": sum(1 for s in impacted_symbols if s["impact_type"] == "transitive"),
        "affected_files": sorted(affected_files),
        "impacted_symbols": impacted_symbols,
        "nodes": layout["nodes"],
        "edges": layout["edges"],
    }
