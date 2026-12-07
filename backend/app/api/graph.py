from typing import Any, Dict, Literal

from fastapi import APIRouter, Query

from app.graph.graph_analysis import (
    analyze_change_impact,
    explore_dependencies,
    get_architecture_graph,
)

router = APIRouter(prefix="/api/repos", tags=["Architecture & Graph"])


@router.get("/{repo_id:path}/graph")
def architecture_graph(repo_id: str) -> Dict[str, Any]:
    """Return the repository dependency graph formatted for React Flow."""
    return get_architecture_graph(repo_id=repo_id)


@router.get("/{repo_id:path}/symbols/{symbol_id}/dependencies")
def symbol_dependencies(
    repo_id: str,
    symbol_id: str,
    depth: int = Query(default=1, ge=1, le=5),
    direction: Literal["upstream", "downstream", "both"] = "both",
) -> Dict[str, Any]:
    """Explore direct and multi-hop dependencies around a symbol."""
    return explore_dependencies(
        repo_id=repo_id,
        symbol_id=symbol_id,
        depth=depth,
        direction=direction,
    )


@router.get("/{repo_id:path}/symbols/{symbol_id}/impact")
def change_impact(
    repo_id: str,
    symbol_id: str,
    depth: int = Query(default=3, ge=1, le=6),
) -> Dict[str, Any]:
    """Analyze upstream symbols and files impacted by modifying a symbol."""
    return analyze_change_impact(
        repo_id=repo_id,
        symbol_id=symbol_id,
        depth=depth,
    )
