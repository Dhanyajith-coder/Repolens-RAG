"""Token estimation and context-window budgeting for retrieved chunks."""

from typing import Any, Dict, List, Optional, Tuple

_TRUNCATION_SUFFIX = "\n# ... truncated to fit token budget"


def estimate_tokens(text: str) -> int:
    """Estimate tokens with a stable 4-character heuristic.

    Empty text costs nothing. The estimate is deterministic so tests can
    assert budgeting without a model tokenizer.
    """
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def truncate_to_tokens(text: str, max_tokens: int) -> str:
    """Shorten text so its estimated token count stays within max_tokens."""
    if max_tokens <= 0 or not text:
        return ""
    if estimate_tokens(text) <= max_tokens:
        return text

    suffix_tokens = estimate_tokens(_TRUNCATION_SUFFIX)
    room = max_tokens - suffix_tokens
    if room <= 0:
        return ""
    shortened = text[: room * 4].rstrip()
    if not shortened:
        return ""
    return shortened + _TRUNCATION_SUFFIX


def format_chunk_for_budget(chunk: Dict[str, Any]) -> str:
    """Format one chunk the same way it is inserted into the prompt."""
    file_path = chunk.get("file_path") or "Unknown file"
    symbol_name = chunk.get("symbol_name") or chunk.get("name") or "Unknown symbol"
    citation_id = chunk.get("citation_id") or ""
    chunk_id = chunk.get("chunk_id") or ""
    start_line = chunk.get("start_line")
    end_line = chunk.get("end_line")

    header: List[str] = []
    prefix = f"[{citation_id}] " if citation_id else ""
    header.append(f"{prefix}File: {file_path}")
    if start_line is not None and end_line is not None:
        header.append(f"Lines: {start_line}-{end_line}")
    header.append(f"Symbol: {symbol_name}")
    if chunk_id:
        header.append(f"chunk_id: {chunk_id}")
    header.append("Code:")
    header.append(str(chunk.get("content") or ""))
    return "\n".join(header)


def chunk_token_cost(chunk: Dict[str, Any]) -> int:
    """Estimate the tokens a formatted chunk contributes to the prompt."""
    return estimate_tokens(format_chunk_for_budget(chunk))


def fit_chunk_to_budget(
    chunk: Dict[str, Any], token_budget: int
) -> Optional[Dict[str, Any]]:
    """Return the chunk, or a truncated copy, when it must occupy token_budget."""
    if token_budget <= 0:
        return None
    if chunk_token_cost(chunk) <= token_budget:
        return chunk

    content = str(chunk.get("content") or "")
    low = 0
    high = estimate_tokens(content)
    best: Optional[Dict[str, Any]] = None
    while low <= high:
        mid = (low + high) // 2
        trial = dict(chunk)
        trial["content"] = truncate_to_tokens(content, mid)
        trial["truncated"] = True
        if trial["content"] and chunk_token_cost(trial) <= token_budget:
            best = trial
            low = mid + 1
        else:
            high = mid - 1
    return best


def select_chunks_within_budget(
    chunks: List[Dict[str, Any]], token_budget: int
) -> Tuple[List[Dict[str, Any]], int, int]:
    """Keep chunks in rank order until the budget is exhausted.

    A single oversized leading chunk is truncated so the prompt still has a
    citable passage. Later chunks are included only when they fit whole.

    Returns the selected chunks, tokens used, and the number of omitted chunks.
    """
    if token_budget <= 0 or not chunks:
        return [], 0, len(chunks)

    selected: List[Dict[str, Any]] = []
    used = 0
    omitted = 0
    truncated_leading = False

    for chunk in chunks:
        cost = chunk_token_cost(chunk)
        if used + cost <= token_budget:
            selected.append(chunk)
            used += cost
            continue

        if not selected and not truncated_leading:
            fitted = fit_chunk_to_budget(chunk, token_budget - used)
            truncated_leading = True
            if fitted is not None:
                selected.append(fitted)
                used += chunk_token_cost(fitted)
                continue

        omitted += 1

    return selected, used, omitted


def apply_token_budget(
    chunks: List[Dict[str, Any]],
    max_tokens: int,
    max_chunks: int = 5,
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Select and label chunks that fit in both the count and token limits.

    Selected chunks receive contiguous citation ids (C1, C2, ...) in the
    order they will appear in the prompt.
    """
    limited = list(chunks[: max(max_chunks, 0)])
    dropped_by_count = max(0, len(chunks) - len(limited))
    provisional: List[Dict[str, Any]] = []
    for index, chunk in enumerate(limited, start=1):
        item = dict(chunk)
        item["citation_id"] = f"C{index}"
        provisional.append(item)

    selected, _, omitted = select_chunks_within_budget(provisional, max_tokens)
    labeled: List[Dict[str, Any]] = []
    for index, chunk in enumerate(selected, start=1):
        item = dict(chunk)
        item["citation_id"] = f"C{index}"
        labeled.append(item)

    while labeled and sum(chunk_token_cost(item) for item in labeled) > max_tokens:
        labeled.pop()
        omitted += 1
        for index, chunk in enumerate(labeled, start=1):
            chunk["citation_id"] = f"C{index}"

    used = sum(chunk_token_cost(item) for item in labeled)
    info = {
        "max_tokens": max_tokens,
        "used_tokens": used,
        "remaining_tokens": max(0, max_tokens - used),
        "chunks_considered": len(limited),
        "chunks_selected": len(labeled),
        "chunks_dropped": omitted + dropped_by_count,
    }
    return labeled, info
