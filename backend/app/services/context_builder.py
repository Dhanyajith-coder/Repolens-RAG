from typing import Any, Dict, List, Optional

from app.config import settings
from app.services.citations import build_citations
from app.services.token_budget import (
    apply_token_budget,
    estimate_tokens,
    format_chunk_for_budget,
)


def _format_graph_context(graph_symbols: Optional[List[Dict[str, Any]]]) -> str:
    """Format related graph symbols into a compact reference block."""
    if not graph_symbols:
        return ""

    lines = ["Related Symbols (Dependency Graph):"]
    for symbol in graph_symbols:
        name = symbol.get("symbol_name") or symbol.get("name", "unknown")
        sym_type = symbol.get("symbol_type") or symbol.get("type", "symbol")
        file_path = symbol.get("file_path", "Unknown file")
        start_line = symbol.get("start_line")
        end_line = symbol.get("end_line")
        distance = symbol.get("distance")

        loc = f"{file_path}:{start_line}-{end_line}" if start_line and end_line else file_path
        hop_note = f" (hop {distance})" if distance is not None else ""
        lines.append(f"- {name} ({sym_type}) at [{loc}]{hop_note}")

    return "\n".join(lines)


def build_context_with_metadata(
    search_results: List[Dict[str, Any]],
    max_chunks: int = 5,
    max_tokens: Optional[int] = None,
    graph_symbols: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Build token-budgeted context for the LLM along with selected chunks and token usage.
    """
    token_limit = max_tokens if max_tokens is not None else settings.default_token_budget
    if not search_results:
        return {
            "context": "",
            "selected_chunks": [],
            "citations": [],
            "budget": {
                "max_tokens": token_limit,
                "used_tokens": 0,
                "remaining_tokens": token_limit,
                "chunks_considered": 0,
                "chunks_selected": 0,
                "chunks_dropped": 0,
            },
        }

    graph_block = _format_graph_context(graph_symbols)
    graph_tokens = estimate_tokens(graph_block) if graph_block else 0
    chunk_token_budget = max(0, token_limit - graph_tokens)

    selected_chunks, budget_info = apply_token_budget(
        search_results,
        max_tokens=chunk_token_budget,
        max_chunks=max_chunks,
    )

    context_parts = [format_chunk_for_budget(chunk) for chunk in selected_chunks]
    if graph_block and selected_chunks:
        context_parts.append(graph_block)
        budget_info["used_tokens"] += graph_tokens
        budget_info["remaining_tokens"] = max(0, token_limit - budget_info["used_tokens"])
        budget_info["max_tokens"] = token_limit

    return {
        "context": "\n\n".join(context_parts),
        "selected_chunks": selected_chunks,
        "citations": build_citations(selected_chunks),
        "budget": budget_info,
    }


def build_context(
    search_results: List[Dict[str, Any]],
    max_chunks: int = 5,
    max_tokens: Optional[int] = None,
    graph_symbols: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """
    Build formatted, token-budgeted context from retrieved code chunks for the AI model.
    """
    result = build_context_with_metadata(
        search_results=search_results,
        max_chunks=max_chunks,
        max_tokens=max_tokens,
        graph_symbols=graph_symbols,
    )
    return result["context"]
