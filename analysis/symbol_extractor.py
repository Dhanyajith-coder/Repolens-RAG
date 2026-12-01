"""Extract schema-compatible symbol records from sanitized source files."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import PurePosixPath
import re

from analysis.ast_parser import ParsedStructure, parse_source
from ingestion.file_content_extractor import ExtractedFileContent

_SYMBOL_KINDS = frozenset({"class", "function", "interface", "method"})
_LINE_BREAK_RE = re.compile(r"\r\n|\r|\n")


@dataclass(frozen=True, slots=True)
class SymbolRecord:
    """One symbol using Team 2's symbols.jsonl fields."""

    symbol_id: str
    repo_id: str
    commit_sha: str
    blob_sha: str
    file_path: str
    symbol_name: str
    qualified_name: str
    symbol_type: str
    start_line: int
    end_line: int


def _validate_inputs(
    extracted_file: ExtractedFileContent,
    repo_id: str,
) -> None:
    if not isinstance(extracted_file, ExtractedFileContent):
        raise TypeError("extracted_file must be an ExtractedFileContent.")
    if not isinstance(repo_id, str) or not repo_id.strip():
        raise ValueError("repo_id must be a non-empty string.")
    for field_name in ("path", "commit_sha", "blob_sha"):
        value = getattr(extracted_file, field_name)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"extracted_file.{field_name} must be a non-empty string.")
    if not isinstance(extracted_file.content, str):
        raise TypeError("extracted_file.content must be a string.")


def _module_identity(file_path: str) -> tuple[str, str]:
    normalized_path = file_path.replace("\\", "/")
    path = PurePosixPath(normalized_path)
    parts = [
        part
        for part in path.with_suffix("").parts
        if part not in {"", "/", "."}
    ]
    if parts and parts[-1] == "__init__":
        parts.pop()
    module_name = ".".join(parts) or path.stem or "module"
    return normalized_path, module_name


def _line_count(source: str) -> int:
    line_breaks = len(_LINE_BREAK_RE.findall(source))
    if source.endswith(("\r", "\n")):
        return max(1, line_breaks)
    return max(1, line_breaks + 1)


def _contains(parent: ParsedStructure, child: ParsedStructure) -> bool:
    return (
        parent.start_byte <= child.start_byte
        and child.end_byte <= parent.end_byte
        and (
            parent.start_byte != child.start_byte
            or parent.end_byte != child.end_byte
        )
    )


def _parent_map(
    structures: list[ParsedStructure],
) -> dict[int, ParsedStructure]:
    scopes = [node for node in structures if node.kind in _SYMBOL_KINDS]
    parents: dict[int, ParsedStructure] = {}
    for node in scopes:
        candidates = [candidate for candidate in scopes if _contains(candidate, node)]
        if candidates:
            parents[id(node)] = min(
                candidates,
                key=lambda candidate: candidate.end_byte - candidate.start_byte,
            )
    return parents


def _scope_name(node: ParsedStructure) -> str:
    if isinstance(node.symbol_name, str) and node.symbol_name.strip():
        return node.symbol_name.strip()
    return f"{node.kind}@{node.start_line}"


def _qualified_name(
    node: ParsedStructure,
    parents: dict[int, ParsedStructure],
    module_name: str,
) -> str:
    enclosing_names: list[str] = []
    parent = parents.get(id(node))
    while parent is not None:
        enclosing_names.append(_scope_name(parent))
        parent = parents.get(id(parent))
    enclosing_names.reverse()
    return ".".join(
        [module_name, *enclosing_names, node.symbol_name.strip()]
    )


def _symbol_id(
    extracted_file: ExtractedFileContent,
    repo_id: str,
    normalized_path: str,
    symbol_name: str,
    qualified_name: str,
    symbol_type: str,
    start_line: int,
    end_line: int,
) -> str:
    identity = {
        "version": "repolens-symbol-v1",
        "repo_id": repo_id,
        "commit_sha": extracted_file.commit_sha,
        "blob_sha": extracted_file.blob_sha,
        "file_path": normalized_path,
        "symbol_name": symbol_name,
        "qualified_name": qualified_name,
        "symbol_type": symbol_type,
        "start_line": start_line,
        "end_line": end_line,
    }
    canonical_identity = json.dumps(
        identity,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical_identity).hexdigest()


def _create_record(
    extracted_file: ExtractedFileContent,
    repo_id: str,
    normalized_path: str,
    symbol_name: str,
    qualified_name: str,
    symbol_type: str,
    start_line: int,
    end_line: int,
) -> SymbolRecord:
    return SymbolRecord(
        symbol_id=_symbol_id(
            extracted_file,
            repo_id,
            normalized_path,
            symbol_name,
            qualified_name,
            symbol_type,
            start_line,
            end_line,
        ),
        repo_id=repo_id,
        commit_sha=extracted_file.commit_sha,
        blob_sha=extracted_file.blob_sha,
        file_path=extracted_file.path,
        symbol_name=symbol_name,
        qualified_name=qualified_name,
        symbol_type=symbol_type,
        start_line=start_line,
        end_line=end_line,
    )


def extract_symbols(
    extracted_file: ExtractedFileContent,
    repo_id: str,
) -> list[SymbolRecord]:
    """Extract symbols from sanitized content without storing source text."""
    _validate_inputs(extracted_file, repo_id)
    if not extracted_file.content:
        return []

    normalized_path, module_name = _module_identity(extracted_file.path)
    parse_result = parse_source(normalized_path, extracted_file.content)
    if parse_result.language is None:
        return []

    records = [
        _create_record(
            extracted_file,
            repo_id,
            normalized_path,
            module_name,
            module_name,
            "module",
            1,
            _line_count(extracted_file.content),
        )
    ]
    if parse_result.has_syntax_errors:
        return records

    structures = sorted(
        (
            node
            for node in parse_result.nodes
            if node.kind in _SYMBOL_KINDS
        ),
        key=lambda node: (node.start_byte, -node.end_byte),
    )
    parents = _parent_map(structures)
    for node in structures:
        if not isinstance(node.symbol_name, str) or not node.symbol_name.strip():
            continue
        symbol_name = node.symbol_name.strip()
        qualified_name = _qualified_name(node, parents, module_name)
        records.append(
            _create_record(
                extracted_file,
                repo_id,
                normalized_path,
                symbol_name,
                qualified_name,
                node.kind,
                node.start_line,
                node.end_line,
            )
        )
    return records
