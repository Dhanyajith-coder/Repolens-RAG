"""Citation generation and validation against retrieved chunks."""

import re
from typing import Any, Dict, List

_TAG_PATTERN = re.compile(r"\[(C\d+)\]")
_PATH_PATTERN = re.compile(
    r"(?P<path>[A-Za-z0-9_./\\-]+\.[A-Za-z0-9]{1,8}):(?P<start>\d+)(?:-(?P<end>\d+))?"
)
_WORD_PATTERN = re.compile(r"[a-z_][a-z0-9_]{1,}", re.IGNORECASE)
_CLAUSE_SPLIT_PATTERN = re.compile(
    r"\s+(?:and|but|whereas|although|however|yet)\s+", re.IGNORECASE
)
_CLAIM_STOPWORDS = {
    "about", "after", "also", "and", "are", "as", "at", "because", "before",
    "being", "between", "but", "by", "can", "does", "for", "from", "has",
    "have", "how", "in", "into", "is", "it", "its", "may", "more", "not",
    "of", "on", "or", "that", "the", "their", "then", "there", "these",
    "this", "through", "to", "under", "use", "uses", "using", "was", "which",
    "while", "with", "within", "would", "you", "your", "defined", "flow",
    "function", "method", "starts", "located", "line", "lines", "file",
    "source", "code", "repository", "repo",
}


def _excerpt(content: str, limit: int = 280) -> str:
    compact = " ".join((content or "").split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1].rstrip() + "…"


def effective_chunk_line_range(chunk: Dict[str, Any]) -> tuple[int, int]:
    """Return the meaningful source lines represented by a chunk.

    AST byte spans can include whitespace after a node and omit indentation
    before it. Ignore only whitespace-only edge lines; keep the stored chunk
    and its indexed metadata untouched.
    """
    start_line = int(chunk.get("start_line") or 0)
    lines = str(chunk.get("content") or "").splitlines()
    first = 0
    last = len(lines) - 1
    while first <= last and not lines[first].strip():
        first += 1
    while last >= first and not lines[last].strip():
        last -= 1
    if first > last:
        return start_line, start_line - 1
    end_line = int(chunk.get("end_line") or start_line)
    if first or last < len(lines) - 1:
        return start_line + first, start_line + last
    return start_line, end_line


def build_citations(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Create file and line citations for chunks already chosen for the prompt."""
    citations: List[Dict[str, Any]] = []
    for index, chunk in enumerate(chunks, start=1):
        start_line, end_line = effective_chunk_line_range(chunk)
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


def _meaningful_terms(text: str) -> set[str]:
    terms = set()
    for token in _WORD_PATTERN.findall(text or ""):
        for part in token.casefold().split("_"):
            if part and part not in _CLAIM_STOPWORDS:
                terms.add(part)
    return terms


def _answer_sentences(answer: str) -> List[str]:
    return [
        part.strip(" \t-*#")
        for part in re.split(r"(?<=[.!?])\s+|\n+", answer or "")
        if part.strip(" \t-*#")
        and not part.strip().startswith("```")
        and not part.strip().endswith(":")
    ]


def validate_citations(
    answer: str,
    citations: List[Dict[str, Any]],
    evidence_chunks: List[Dict[str, Any]] | None = None,
    repo_id: str | None = None,
) -> Dict[str, Any]:
    """Check citation tags and file:line references against retrieved chunks.

    Check IDs, repository and source ranges, per-sentence references, and
    conservative lexical support from the cited retrieved chunk. This is a
    fail-closed grounding check, not a proof of semantic entailment.
    """
    by_id = {item["citation_id"]: item for item in citations}
    evidence_by_chunk = {
        str(chunk.get("chunk_id") or ""): chunk
        for chunk in evidence_chunks or []
    }
    issues: List[Dict[str, str]] = []
    referenced: List[str] = []

    if len(by_id) != len(citations):
        issues.append(
            {
                "severity": "error",
                "type": "duplicate_citation_id",
                "detail": "Citation IDs must map to one retrieved chunk each.",
            }
        )

    if evidence_chunks is not None:
        for citation in citations:
            chunk_id = str(citation.get("chunk_id") or "")
            evidence = evidence_by_chunk.get(chunk_id)
            if evidence is None:
                issues.append(
                    {
                        "severity": "error",
                        "type": "citation_chunk_mismatch",
                        "detail": f"{citation['citation_id']} does not map to a retrieved chunk.",
                    }
                )
                continue
            citation_range = (
                citation.get("start_line"),
                citation.get("end_line"),
            )
            evidence_range = effective_chunk_line_range(evidence)
            if (
                citation.get("repo_id") != evidence.get("repo_id")
                or str(citation.get("file_path", "")).replace("\\", "/")
                != str(evidence.get("file_path", "")).replace("\\", "/")
                or citation_range != evidence_range
            ):
                issues.append(
                    {
                        "severity": "error",
                        "type": "citation_chunk_mismatch",
                        "detail": (
                            f"{citation['citation_id']} file, repository, or line range "
                            "does not match its retrieved chunk."
                        ),
                    }
                )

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
    if repo_id:
        for item in citations:
            if item.get("repo_id") != repo_id:
                issues.append(
                    {
                        "severity": "error",
                        "type": "repository_mismatch",
                        "detail": f"{item['citation_id']} belongs to another repository.",
                    }
                )

    sentences = _answer_sentences(answer) if citations else []
    for sentence in sentences:
        sentence_ids = [
            match.group(1)
            for match in _TAG_PATTERN.finditer(sentence)
            if match.group(1) in by_id
        ]
        claim_text = _PATH_PATTERN.sub("", _TAG_PATTERN.sub("", sentence))
        claim_clauses = [
            _PATH_PATTERN.sub("", clause).strip()
            for clause in _CLAUSE_SPLIT_PATTERN.split(
                _PATH_PATTERN.sub("", _TAG_PATTERN.sub("", sentence))
            )
        ]
        for claim_clause in claim_clauses:
            claim_terms = _meaningful_terms(claim_clause)
            if claim_terms and not sentence_ids:
                issues.append(
                    {
                        "severity": "error",
                        "type": "uncited_claim",
                        "detail": "A factual sentence has no retrieved citation ID.",
                    }
                )
                continue
            if not claim_terms or not sentence_ids:
                continue

            supported = False
            for citation_id in sentence_ids:
                citation = by_id[citation_id]
                evidence = evidence_by_chunk.get(
                    str(citation.get("chunk_id") or "")
                )
                evidence_text = (
                    str(evidence.get("content") or "")
                    if evidence is not None
                    else str(citation.get("excerpt") or "")
                )
                evidence_terms = _meaningful_terms(evidence_text)
                matched = claim_terms & evidence_terms
                minimum_matches = min(2, len(claim_terms))
                if (
                    len(matched) >= minimum_matches
                    and len(matched) / len(claim_terms) >= 0.35
                ):
                    supported = True
                    break

            if not supported:
                issues.append(
                    {
                        "severity": "error",
                        "type": "unsupported_claim",
                        "detail": (
                            "At least one factual clause lacks sufficient support "
                            "from an individually cited retrieved chunk."
                        ),
                    }
                )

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
        sentence_start = max(
            (answer or "").rfind(mark, 0, match.start()) + 1
            for mark in (".", "!", "?", "\n")
        )
        sentence_end_candidates = [
            (answer or "").find(mark, match.end())
            for mark in (".", "!", "?", "\n")
            if (answer or "").find(mark, match.end()) >= 0
        ]
        sentence_end = min(sentence_end_candidates) if sentence_end_candidates else len(answer or "")
        next_reference = _PATH_PATTERN.search(
            answer or "", match.end(), sentence_end
        )
        reference_end = (
            next_reference.start() if next_reference else sentence_end
        )
        local_ids = {
            citation_match.group(1)
            for citation_match in _TAG_PATTERN.finditer((answer or "")[sentence_start:reference_end])
            if citation_match.start() + sentence_start >= match.end()
        }
        covering = [
            item
            for item in citations
            if item["file_path"].replace("\\", "/") == path
            and int(item["start_line"]) <= start
            and end <= int(item["end_line"])
            and item["citation_id"] in local_ids
        ]
        if not covering or len({item["citation_id"] for item in covering}) != len(local_ids):
            issues.append(
                {
                    "severity": "error",
                    "type": (
                        "citation_file_mismatch"
                        if local_ids
                        else "line_out_of_range"
                    ),
                    "detail": (
                        f"No cited chunk for this sentence matches {path}:{start}-{end}."
                    ),
                }
            )

    if citations and not referenced:
        issues.append(
            {
                "severity": "error",
                "type": "no_citations",
                "detail": "The answer did not reference any retrieved citation ids.",
            }
        )

    return {
        "valid": not any(issue["severity"] == "error" for issue in issues),
        "referenced": referenced,
        "issues": issues,
    }
