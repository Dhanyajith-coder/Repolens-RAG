"""Create non-overlapping, schema-compatible chunks from sanitized files."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re

from analysis.ast_parser import ASTParseResult, ParsedStructure, parse_source
from ingestion.file_content_extractor import ExtractedFileContent

DEFAULT_MAX_CHUNK_BYTES = 8_000
_SYMBOL_KINDS = frozenset({"class", "function", "method"})
_DOCUMENTATION_EXTENSIONS = frozenset(
    {".adoc", ".markdown", ".md", ".mdx", ".rst", ".txt"}
)
_CONFIGURATION_EXTENSIONS = frozenset(
    {
        ".cfg",
        ".conf",
        ".ini",
        ".json",
        ".json5",
        ".jsonc",
        ".properties",
        ".toml",
        ".xml",
        ".yaml",
        ".yml",
    }
)
_CONFIGURATION_FILENAMES = frozenset(
    {
        ".dockerignore",
        ".env",
        ".editorconfig",
        ".gitattributes",
        ".gitignore",
        ".npmrc",
        ".nvmrc",
        "gemfile",
        "gemfile.lock",
        "gnumakefile",
        "makefile",
        "pipfile",
        "pipfile.lock",
        "procfile",
        "dockerfile",
    }
)
_LINE_BREAK_RE = re.compile(rb"\r\n|\r|\n")
_PARAGRAPH_BREAK_RE = re.compile(rb"(?:\r\n|\r|\n)[ \t]*(?:\r\n|\r|\n)")


@dataclass(frozen=True, slots=True)
class ChunkRecord:
    """One chunk serialized using the Team 2 chunks.jsonl fields."""

    chunk_id: str
    repo_id: str
    commit_sha: str
    blob_sha: str
    file_path: str
    symbol_name: str | None
    start_line: int
    end_line: int
    chunk_type: str
    content: str


@dataclass(frozen=True, slots=True)
class _ChunkSpan:
    start_byte: int
    end_byte: int
    chunk_type: str
    symbol_name: str | None


def _validate_inputs(
    extracted_file: ExtractedFileContent,
    repo_id: str,
    max_chunk_bytes: int,
) -> None:
    if not isinstance(extracted_file, ExtractedFileContent):
        raise TypeError("extracted_file must be an ExtractedFileContent.")
    if not isinstance(repo_id, str) or not repo_id.strip():
        raise ValueError("repo_id must be a non-empty string.")
    if (
        isinstance(max_chunk_bytes, bool)
        or not isinstance(max_chunk_bytes, int)
        or max_chunk_bytes < 4
    ):
        raise ValueError("max_chunk_bytes must be an integer of at least 4.")


def _contains(parent: ParsedStructure, child: ParsedStructure) -> bool:
    return (
        parent.start_byte <= child.start_byte
        and child.end_byte <= parent.end_byte
        and (
            parent.start_byte != child.start_byte
            or parent.end_byte != child.end_byte
        )
    )


def _file_level_symbol(file_path: str) -> str:
    return f"file:{file_path}"


def _code_symbol_name(symbol_name: str | None, file_path: str) -> str:
    if isinstance(symbol_name, str) and symbol_name.strip():
        return symbol_name.strip()
    return _file_level_symbol(file_path)


def _symbol_tree(
    symbols: list[ParsedStructure],
) -> tuple[list[ParsedStructure], dict[int, list[ParsedStructure]]]:
    children: dict[int, list[ParsedStructure]] = {id(node): [] for node in symbols}
    roots: list[ParsedStructure] = []
    for node in symbols:
        parents = [candidate for candidate in symbols if _contains(candidate, node)]
        if not parents:
            roots.append(node)
            continue
        parent = min(
            parents,
            key=lambda item: item.end_byte - item.start_byte,
        )
        children[id(parent)].append(node)

    for child_nodes in children.values():
        child_nodes.sort(key=lambda item: (item.start_byte, item.end_byte))
    roots.sort(key=lambda item: (item.start_byte, item.end_byte))
    return roots, children


def _split_range(
    start_byte: int,
    end_byte: int,
    chunk_type: str,
    symbol_name: str | None,
    source: bytes,
    max_chunk_bytes: int,
    prefer_paragraphs: bool = False,
) -> list[_ChunkSpan]:
    if start_byte >= end_byte or not source[start_byte:end_byte].strip():
        return []

    spans: list[_ChunkSpan] = []
    cursor = start_byte
    while cursor < end_byte:
        limit = min(cursor + max_chunk_bytes, end_byte)
        if limit == end_byte:
            boundary = end_byte
        else:
            boundary = -1
            if prefer_paragraphs:
                paragraph_breaks = list(
                    _PARAGRAPH_BREAK_RE.finditer(source, cursor, limit)
                )
                if paragraph_breaks:
                    boundary = paragraph_breaks[-1].end()

            if boundary < 0:
                line_boundary = None
                for line_break in _LINE_BREAK_RE.finditer(source, cursor, end_byte):
                    if line_break.end() > limit:
                        break
                    line_boundary = line_break.end()
                if line_boundary is not None:
                    boundary = line_boundary
                else:
                    boundary = limit
                    if (
                        boundary < end_byte
                        and boundary > cursor
                        and source[boundary - 1 : boundary + 1] == b"\r\n"
                    ):
                        boundary -= 1
                    while (
                        boundary > cursor
                        and boundary < end_byte
                        and source[boundary] & 0xC0 == 0x80
                    ):
                        boundary -= 1
                    if boundary == cursor:
                        boundary = limit
                        while (
                            boundary < end_byte
                            and source[boundary] & 0xC0 == 0x80
                        ):
                            boundary += 1

        if boundary <= cursor:
            boundary = min(cursor + max_chunk_bytes, end_byte)
        spans.append(
            _ChunkSpan(
                start_byte=cursor,
                end_byte=boundary,
                chunk_type=chunk_type,
                symbol_name=symbol_name,
            )
        )
        cursor = boundary
    return spans


def _chunk_symbol(
    node: ParsedStructure,
    children: dict[int, list[ParsedStructure]],
    source: bytes,
    max_chunk_bytes: int,
    file_path: str,
) -> list[_ChunkSpan]:
    direct_children = children[id(node)]
    requires_member_chunks = (
        node.kind == "class"
        and any(child.kind in {"function", "method"} for child in direct_children)
    )
    node_size = node.end_byte - node.start_byte
    if node_size <= max_chunk_bytes and not requires_member_chunks:
        return [
            _ChunkSpan(
                start_byte=node.start_byte,
                end_byte=node.end_byte,
                chunk_type="code",
                symbol_name=_code_symbol_name(node.symbol_name, file_path),
            )
        ]

    if not direct_children:
        return _split_range(
            node.start_byte,
            node.end_byte,
            "code",
            _code_symbol_name(node.symbol_name, file_path),
            source,
            max_chunk_bytes,
        )

    spans: list[_ChunkSpan] = []
    cursor = node.start_byte
    for child in direct_children:
        spans.extend(
            _split_range(
                cursor,
                child.start_byte,
                "code",
                _code_symbol_name(node.symbol_name, file_path),
                source,
                max_chunk_bytes,
            )
        )
        spans.extend(
            _chunk_symbol(child, children, source, max_chunk_bytes, file_path)
        )
        cursor = child.end_byte
    spans.extend(
        _split_range(
            cursor,
            node.end_byte,
            "code",
            _code_symbol_name(node.symbol_name, file_path),
            source,
            max_chunk_bytes,
        )
    )
    return spans


def _module_import_spans(
    imports: list[ParsedStructure],
    source: bytes,
    max_chunk_bytes: int,
    file_path: str,
) -> list[_ChunkSpan]:
    if not imports:
        return []

    spans: list[_ChunkSpan] = []
    group_start = imports[0].start_byte
    group_end = imports[0].end_byte
    group_imports = [imports[0]]
    for node in imports[1:]:
        gap = source[group_end : node.start_byte]
        candidate_size = node.end_byte - group_start
        if not gap.strip() and candidate_size <= max_chunk_bytes:
            group_end = node.end_byte
            group_imports.append(node)
            continue
        spans.extend(
            _split_range(
                group_start,
                group_end,
                "code",
                _import_symbol_name(group_imports, file_path),
                source,
                max_chunk_bytes,
            )
        )
        group_start = node.start_byte
        group_end = node.end_byte
        group_imports = [node]

    spans.extend(
        _split_range(
            group_start,
            group_end,
            "code",
            _import_symbol_name(group_imports, file_path),
            source,
            max_chunk_bytes,
        )
    )
    return spans


def _import_symbol_name(
    imports: list[ParsedStructure],
    file_path: str,
) -> str:
    names = [
        item.symbol_name.strip()
        for item in imports
        if isinstance(item.symbol_name, str) and item.symbol_name.strip()
    ]
    return _code_symbol_name(", ".join(names), file_path)


def _is_documentation(file_path: str, content: bytes) -> bool:
    if Path(file_path).suffix.casefold() in _DOCUMENTATION_EXTENSIONS:
        return True

    text = content.decode("utf-8").strip()
    if text.startswith(('"""', "'''", "/*")):
        return True
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return False
    comment_prefixes = ("#", "//", "/*", "*", '"""', "'''")
    return all(line.startswith(comment_prefixes) for line in lines)


def _is_configuration(file_path: str) -> bool:
    filename = Path(file_path).name.casefold()
    return (
        Path(file_path).suffix.casefold() in _CONFIGURATION_EXTENSIONS
        or filename in _CONFIGURATION_FILENAMES
        or filename.startswith(".env.")
        or (
            filename.endswith(".txt")
            and filename.startswith(("requirements", "constraints"))
        )
    )


def _fallback_spans(
    file_path: str,
    start_byte: int,
    end_byte: int,
    source: bytes,
    max_chunk_bytes: int,
) -> list[_ChunkSpan]:
    if start_byte >= end_byte or not source[start_byte:end_byte].strip():
        return []
    if _is_configuration(file_path):
        chunk_type = "config"
        symbol_name = None
    elif _is_documentation(file_path, source[start_byte:end_byte]):
        chunk_type = "doc"
        symbol_name = None
    else:
        chunk_type = "code"
        symbol_name = _file_level_symbol(file_path)
    return _split_range(
        start_byte,
        end_byte,
        chunk_type,
        symbol_name,
        source,
        max_chunk_bytes,
        prefer_paragraphs=chunk_type == "doc",
    )


def _uncovered_spans(
    spans: list[_ChunkSpan],
    source_size: int,
) -> list[tuple[int, int]]:
    uncovered: list[tuple[int, int]] = []
    cursor = 0
    for span in sorted(spans, key=lambda item: (item.start_byte, item.end_byte)):
        if span.start_byte > cursor:
            uncovered.append((cursor, span.start_byte))
        cursor = max(cursor, span.end_byte)
    if cursor < source_size:
        uncovered.append((cursor, source_size))
    return uncovered


def _attach_whitespace_gaps(
    spans: list[_ChunkSpan],
    source: bytes,
    max_chunk_bytes: int,
) -> list[_ChunkSpan]:
    ordered = sorted(spans, key=lambda item: (item.start_byte, item.end_byte))
    for gap_start, gap_end in _uncovered_spans(ordered, len(source)):
        if source[gap_start:gap_end].strip():
            continue

        previous_index = next(
            (
                index
                for index in range(len(ordered) - 1, -1, -1)
                if ordered[index].end_byte <= gap_start
            ),
            None,
        )
        next_index = next(
            (
                index
                for index, span in enumerate(ordered)
                if span.start_byte >= gap_end
            ),
            None,
        )

        if (
            previous_index is not None
            and gap_end - ordered[previous_index].start_byte <= max_chunk_bytes
        ):
            previous = ordered[previous_index]
            ordered[previous_index] = _ChunkSpan(
                start_byte=previous.start_byte,
                end_byte=gap_end,
                chunk_type=previous.chunk_type,
                symbol_name=previous.symbol_name,
            )
        elif (
            next_index is not None
            and ordered[next_index].end_byte - gap_start <= max_chunk_bytes
        ):
            following = ordered[next_index]
            ordered[next_index] = _ChunkSpan(
                start_byte=gap_start,
                end_byte=following.end_byte,
                chunk_type=following.chunk_type,
                symbol_name=following.symbol_name,
            )
    return ordered


def _line_starts(source: bytes) -> list[int]:
    return [0, *(match.end() for match in _LINE_BREAK_RE.finditer(source))]


def _line_number(offset: int, starts: list[int]) -> int:
    return bisect_right(starts, offset)


def _chunk_id(
    repo_id: str,
    extracted_file: ExtractedFileContent,
    span: _ChunkSpan,
) -> str:
    identity = json.dumps(
        [
            "repolens-chunk-v1",
            repo_id,
            extracted_file.commit_sha,
            extracted_file.blob_sha,
            extracted_file.path,
            span.chunk_type,
            span.symbol_name,
            span.start_byte,
            span.end_byte,
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(identity).hexdigest()


def chunk_file(
    extracted_file: ExtractedFileContent,
    repo_id: str,
    max_chunk_bytes: int = DEFAULT_MAX_CHUNK_BYTES,
) -> list[ChunkRecord]:
    """Create non-overlapping chunks using only sanitized extracted content."""
    _validate_inputs(extracted_file, repo_id, max_chunk_bytes)
    source = extracted_file.content.encode("utf-8")
    if not source:
        return []

    parse_result: ASTParseResult = parse_source(
        extracted_file.path,
        extracted_file.content,
    )
    spans: list[_ChunkSpan] = []
    if parse_result.language is None or parse_result.has_syntax_errors:
        spans.extend(
            _fallback_spans(
                extracted_file.path,
                0,
                len(source),
                source,
                max_chunk_bytes,
            )
        )
    else:
        structures = parse_result.nodes
        symbols = [node for node in structures if node.kind in _SYMBOL_KINDS]
        roots, children = _symbol_tree(symbols)
        for root in roots:
            spans.extend(
                _chunk_symbol(
                    root,
                    children,
                    source,
                    max_chunk_bytes,
                    extracted_file.path,
                )
            )

        module_imports = [
            node
            for node in structures
            if node.kind == "import"
            and not any(_contains(symbol, node) for symbol in symbols)
        ]
        spans.extend(
            _module_import_spans(
                module_imports,
                source,
                max_chunk_bytes,
                extracted_file.path,
            )
        )

        spans = _attach_whitespace_gaps(spans, source, max_chunk_bytes)
        for start_byte, end_byte in _uncovered_spans(spans, len(source)):
            spans.extend(
                _fallback_spans(
                    extracted_file.path,
                    start_byte,
                    end_byte,
                    source,
                    max_chunk_bytes,
                )
            )

    starts = _line_starts(source)
    records: list[ChunkRecord] = []
    for span in sorted(spans, key=lambda item: (item.start_byte, item.end_byte)):
        content = source[span.start_byte : span.end_byte].decode("utf-8")
        records.append(
            ChunkRecord(
                chunk_id=_chunk_id(repo_id, extracted_file, span),
                repo_id=repo_id,
                commit_sha=extracted_file.commit_sha,
                blob_sha=extracted_file.blob_sha,
                file_path=extracted_file.path,
                symbol_name=span.symbol_name,
                start_line=_line_number(span.start_byte, starts),
                end_line=_line_number(span.end_byte - 1, starts),
                chunk_type=span.chunk_type,
                content=content,
            )
        )
    return records
