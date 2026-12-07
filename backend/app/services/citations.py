"""Citation generation and validation against retrieved chunks."""

import re
from typing import Any, Dict, List

_TAG_PATTERN = re.compile(r"\[(C\d+)\]")
_PATH_PATTERN = re.compile(
    r"(?P<path>[A-Za-z0-9_./\\-]+\.[A-Za-z0-9]{1,8}):(?P<start>\d+)(?:-(?P<end>\d+))?"
)


def _excerpt(content: str, limit: int = 280) -> str:
    compact = " ".join((content or "").split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1].rstrip() + "…"


def build_citations(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Create file and line citations for chunks already chosen for the prompt."""
    citations: List[Dict[str, Any]] = []
    for index, chunk in enumerate(chunks, start=1):
        start_line = int(chunk.get("start_line") or 0)
        end_line = int(chunk.get("end_line") or 0)
        citations.append(
            {
                "citation_id": chunk.get("citation_id") or f"C{index}",
                "chunk_id": str(chunk.get("chunk_id") or ""),
                "repo_id": chunk.get("repo_id", ""),
                "file_path": chunk.get("file_path") or "Unknown file",
                "symbol_name": chunk.get("symbol_name") or chunk.get("name") or "",
                "start_line": start_line,
                "end_line": end_line,
                "chunk_type": chunk.get("chunk_type", "code"),
                "excerpt": _excerpt(str(chunk.get("content") or "")),
            }
        )
    return citations


def validate_citations(answer: str, citations: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Check citation tags and file:line references against retrieved chunks.

    Unknown tags, unknown files, and line numbers outside a retrieved range
    are errors. An answer that never cites retrieved context is a warning.
    `valid` is true only when there are no error-severity issues.
    """
    by_id = {item["citation_id"]: item for item in citations}
    issues: List[Dict[str, str]] = []
    referenced: List[str] = []

    for match in _TAG_PATTERN.finditer(answer or ""):
        citation_id = match.group(1)
        if citation_id not in referenced:
            referenced.append(citation_id)
        if citation_id not in by_id:
            issues.append(
                {
                    "severity": "error",
                    "type": "unknown_citation",
                    "detail": f"{citation_id} is not one of the retrieved citations.",
                }
            )

    known_paths = {item["file_path"].replace("\\", "/") for item in citations}
    for match in _PATH_PATTERN.finditer(answer or ""):
        path = match.group("path").replace("\\", "/")
        start = int(match.group("start"))
        end = int(match.group("end") or start)
        if path not in known_paths:
            issues.append(
                {
                    "severity": "error",
                    "type": "unknown_file",
                    "detail": f"{path} is not in the retrieved context.",
                }
            )
            continue
        covering = [
            item
            for item in citations
            if item["file_path"].replace("\\", "/") == path
            and int(item["start_line"]) <= start
            and end <= int(item["end_line"])
        ]
        if not covering:
            issues.append(
                {
                    "severity": "error",
                    "type": "line_out_of_range",
                    "detail": (
                        f"{path}:{start}-{end} is outside the retrieved line ranges."
                    ),
                }
            )

    if citations and not referenced and not _PATH_PATTERN.search(answer or ""):
        issues.append(
            {
                "severity": "warning",
                "type": "no_citations",
                "detail": "The answer did not reference any retrieved citation ids.",
            }
        )

    return {
        "valid": not any(issue["severity"] == "error" for issue in issues),
        "referenced": referenced,
        "issues": issues,
    }
