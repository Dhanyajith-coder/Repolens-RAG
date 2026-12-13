"""Generate and safely export RepoLens JSONL records."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any

from analysis.relationship_extractor import (
    RelationshipRecord,
    extract_relationships,
)
from analysis.symbol_extractor import SymbolRecord, extract_symbols
from chunking.code_chunker import ChunkRecord, chunk_file
from ingestion.file_content_extractor import (
    ExtractedFileContent,
    FileContentExtractionResult,
)
from ingestion.secret_scanner import scan_and_redact_secrets

_CHUNK_FIELDS = (
    "chunk_id",
    "repo_id",
    "commit_sha",
    "blob_sha",
    "file_path",
    "symbol_name",
    "start_line",
    "end_line",
    "chunk_type",
    "content",
)
_SYMBOL_FIELDS = (
    "symbol_id",
    "repo_id",
    "commit_sha",
    "blob_sha",
    "file_path",
    "symbol_name",
    "qualified_name",
    "symbol_type",
    "start_line",
    "end_line",
)
_RELATIONSHIP_FIELDS = (
    "relationship_id",
    "repo_id",
    "commit_sha",
    "source_symbol_id",
    "target_symbol_id",
    "relationship_type",
    "confidence",
)
_OUTPUT_NAMES = ("chunks.jsonl", "symbols.jsonl", "relationships.jsonl")
_CHUNK_TYPES = frozenset({"code", "doc", "config"})
_SYMBOL_TYPES = frozenset({"function", "class", "method", "interface", "module"})
_RELATIONSHIP_TYPES = frozenset(
    {"imports", "calls", "inherits", "contains", "references"}
)
_CONFIDENCE_VALUES = frozenset({"resolved", "ambiguous", "unresolved"})


class JsonlExportError(RuntimeError):
    """Raised when JSONL output replacement fails."""


@dataclass(frozen=True, slots=True)
class JsonlExportPaths:
    """Paths to the three generated JSONL files."""

    chunks: Path
    symbols: Path
    relationships: Path


def _validate_common_inputs(
    extraction_result: FileContentExtractionResult,
    repo_id: str,
    commit_sha: str,
) -> list[ExtractedFileContent]:
    if not isinstance(extraction_result, FileContentExtractionResult):
        raise TypeError(
            "extraction_result must be a FileContentExtractionResult."
        )
    if not isinstance(repo_id, str) or not repo_id.strip():
        raise ValueError("repo_id must be a non-empty string.")
    if not isinstance(commit_sha, str) or not commit_sha.strip():
        raise ValueError("commit_sha must be a non-empty string.")
    if not isinstance(extraction_result.extracted, list):
        raise TypeError("extraction_result.extracted must be a list.")

    sanitized_files: list[ExtractedFileContent] = []
    seen_paths: set[str] = set()
    for extracted_file in extraction_result.extracted:
        if not isinstance(extracted_file, ExtractedFileContent):
            raise TypeError(
                "extraction_result.extracted must contain ExtractedFileContent objects."
            )
        for field_name in ("path", "commit_sha", "blob_sha"):
            value = getattr(extracted_file, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"extracted_file.{field_name} must be a non-empty string."
                )
        if not isinstance(extracted_file.content, str):
            raise TypeError("extracted_file.content must be a string.")
        if extracted_file.commit_sha != commit_sha:
            raise ValueError(
                "Every extracted file must match the requested commit."
            )
        if extracted_file.path in seen_paths:
            raise ValueError("Extracted file paths must be unique.")
        seen_paths.add(extracted_file.path)

        # Re-scan at the export boundary so manually constructed extraction
        # results cannot pass unsanitized text to downstream processors.
        scan_result = scan_and_redact_secrets(extracted_file.content)
        sanitized_files.append(
            replace(extracted_file, content=scan_result.sanitized_content)
        )
    return sanitized_files


def _records_as_dicts(
    records: list[Any],
    record_type: type[Any],
    fields: tuple[str, ...],
    id_field: str,
    description: str,
) -> list[dict[str, Any]]:
    records_by_id: dict[str, dict[str, Any]] = {}
    for record in records:
        if not isinstance(record, record_type):
            raise TypeError(f"{description} records have an invalid type.")
        record_dict = asdict(record)
        if tuple(record_dict) != fields:
            raise ValueError(f"{description} record has an invalid schema.")
        record_id = record_dict[id_field]
        if not isinstance(record_id, str) or not record_id.strip():
            raise ValueError(f"{description} record ID must be a non-empty string.")
        existing = records_by_id.get(record_id)
        if existing is not None and existing != record_dict:
            raise ValueError("Conflicting records share the same ID.")
        records_by_id[record_id] = record_dict
    return [records_by_id[record_id] for record_id in sorted(records_by_id)]


def _require_non_empty_strings(
    record: dict[str, Any],
    fields: tuple[str, ...],
    description: str,
) -> None:
    for field in fields:
        value = record[field]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{description} field {field} must be a non-empty string.")


def _validate_line_numbers(record: dict[str, Any], description: str) -> None:
    start_line = record["start_line"]
    end_line = record["end_line"]
    if (
        isinstance(start_line, bool)
        or not isinstance(start_line, int)
        or start_line <= 0
        or isinstance(end_line, bool)
        or not isinstance(end_line, int)
        or end_line <= 0
        or end_line < start_line
    ):
        raise ValueError(f"{description} line range is invalid.")


def _validate_records(
    chunks: list[dict[str, Any]],
    symbols: list[dict[str, Any]],
    relationships: list[dict[str, Any]],
    repo_id: str,
    commit_sha: str,
) -> None:
    for chunk in chunks:
        _require_non_empty_strings(
            chunk,
            ("chunk_id", "repo_id", "commit_sha", "blob_sha", "file_path", "content"),
            "Chunk",
        )
        if chunk["repo_id"] != repo_id or chunk["commit_sha"] != commit_sha:
            raise ValueError("Chunk repository or commit does not match the export.")
        _validate_line_numbers(chunk, "Chunk")
        if chunk["chunk_type"] not in _CHUNK_TYPES:
            raise ValueError("Chunk type is not allowed by the schema.")
        symbol_name = chunk["symbol_name"]
        if chunk["chunk_type"] == "code":
            if not isinstance(symbol_name, str) or not symbol_name.strip():
                raise ValueError("Code chunks require a non-empty symbol_name.")
        elif symbol_name is not None and not isinstance(symbol_name, str):
            raise ValueError("Documentation/configuration symbol_name must be null or a string.")

    symbol_ids: dict[str, dict[str, Any]] = {}
    for symbol in symbols:
        _require_non_empty_strings(
            symbol,
            (
                "symbol_id",
                "repo_id",
                "commit_sha",
                "blob_sha",
                "file_path",
                "symbol_name",
                "qualified_name",
            ),
            "Symbol",
        )
        if symbol["repo_id"] != repo_id or symbol["commit_sha"] != commit_sha:
            raise ValueError("Symbol repository or commit does not match the export.")
        _validate_line_numbers(symbol, "Symbol")
        if symbol["symbol_type"] not in _SYMBOL_TYPES:
            raise ValueError("Symbol type is not allowed by the schema.")
        symbol_ids[symbol["symbol_id"]] = symbol

    for relationship in relationships:
        _require_non_empty_strings(
            relationship,
            ("relationship_id", "repo_id", "commit_sha", "source_symbol_id"),
            "Relationship",
        )
        if (
            relationship["repo_id"] != repo_id
            or relationship["commit_sha"] != commit_sha
        ):
            raise ValueError(
                "Relationship repository or commit does not match the export."
            )
        if relationship["relationship_type"] not in _RELATIONSHIP_TYPES:
            raise ValueError("Relationship type is not allowed by the schema.")
        confidence = relationship["confidence"]
        if confidence not in _CONFIDENCE_VALUES:
            raise ValueError("Relationship confidence is not allowed by the schema.")
        if relationship["source_symbol_id"] not in symbol_ids:
            raise ValueError("Relationship source does not reference an exported symbol.")

        target_id = relationship["target_symbol_id"]
        if target_id is not None and not isinstance(target_id, str):
            raise ValueError("Relationship target_symbol_id must be null or a string.")
        if confidence == "unresolved":
            if target_id is not None:
                raise ValueError("Unresolved relationship targets must be null.")
        elif not isinstance(target_id, str) or target_id not in symbol_ids:
            raise ValueError(
                "Resolved relationship targets must reference an exported symbol."
            )


def _serialize_records(records: list[dict[str, Any]]) -> str:
    return "".join(
        json.dumps(
            record,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
        for record in records
    )


def _write_staged_file(path: Path, content: str) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as output_file:
        output_file.write(content)
        output_file.flush()
        os.fsync(output_file.fileno())


def _replace_outputs(output_dir: Path, contents: dict[str, str]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    if not output_dir.is_dir():
        raise ValueError("output_dir must be a directory.")

    targets = {name: output_dir / name for name in _OUTPUT_NAMES}
    for target in targets.values():
        if target.is_symlink():
            raise ValueError("JSONL output paths must not be symbolic links.")
        if target.exists() and not target.is_file():
            raise ValueError("JSONL output paths must be regular files.")

    with tempfile.TemporaryDirectory(
        prefix=".rlx-",
        # Ingestion already writes to a nested staging directory. Keeping this
        # temporary sibling short avoids exceeding Windows path limits while
        # remaining on the same volume for atomic os.replace operations.
        dir=output_dir.parent,
    ) as temporary_directory:
        temporary_path = Path(temporary_directory)
        staged_dir = temporary_path / "staged"
        backup_dir = temporary_path / "backups"
        staged_dir.mkdir()
        backup_dir.mkdir()

        for name in _OUTPUT_NAMES:
            _write_staged_file(staged_dir / name, contents[name])

        had_original: dict[str, bool] = {}
        for name, target in targets.items():
            had_original[name] = target.exists()
            if had_original[name]:
                shutil.copy2(target, backup_dir / name)

        try:
            for name in _OUTPUT_NAMES:
                os.replace(staged_dir / name, targets[name])
        except OSError as replace_error:
            rollback_errors: list[str] = []
            for name, target in targets.items():
                try:
                    if had_original[name]:
                        os.replace(backup_dir / name, target)
                    elif target.exists() or target.is_symlink():
                        target.unlink()
                except OSError:
                    rollback_errors.append(name)

            if rollback_errors:
                raise JsonlExportError(
                    "JSONL replacement failed and rollback was incomplete."
                ) from replace_error
            raise JsonlExportError(
                "JSONL replacement failed; previous outputs were restored."
            ) from replace_error


def export_jsonl_files(
    extraction_result: FileContentExtractionResult,
    repo_id: str,
    commit_sha: str,
    output_dir: str | os.PathLike[str],
) -> JsonlExportPaths:
    """Generate and write the three schema-compatible JSONL files."""
    sanitized_files = _validate_common_inputs(
        extraction_result,
        repo_id,
        commit_sha,
    )
    if not isinstance(output_dir, (str, os.PathLike)):
        raise TypeError("output_dir must be a path.")
    if not os.fspath(output_dir).strip():
        raise ValueError("output_dir must be a non-empty path.")
    destination = Path(output_dir)

    chunks = [
        chunk
        for extracted_file in sanitized_files
        for chunk in chunk_file(extracted_file, repo_id)
    ]
    symbols = [
        symbol
        for extracted_file in sanitized_files
        for symbol in extract_symbols(extracted_file, repo_id)
    ]
    relationships = extract_relationships(
        sanitized_files,
        symbols,
        repo_id,
        commit_sha,
    )

    chunk_dicts = _records_as_dicts(
        chunks,
        ChunkRecord,
        _CHUNK_FIELDS,
        "chunk_id",
        "Chunk",
    )
    symbol_dicts = _records_as_dicts(
        symbols,
        SymbolRecord,
        _SYMBOL_FIELDS,
        "symbol_id",
        "Symbol",
    )
    relationship_dicts = _records_as_dicts(
        relationships,
        RelationshipRecord,
        _RELATIONSHIP_FIELDS,
        "relationship_id",
        "Relationship",
    )
    _validate_records(
        chunk_dicts,
        symbol_dicts,
        relationship_dicts,
        repo_id,
        commit_sha,
    )

    contents = {
        "chunks.jsonl": _serialize_records(chunk_dicts),
        "symbols.jsonl": _serialize_records(symbol_dicts),
        "relationships.jsonl": _serialize_records(relationship_dicts),
    }
    _replace_outputs(destination, contents)
    return JsonlExportPaths(
        chunks=destination / "chunks.jsonl",
        symbols=destination / "symbols.jsonl",
        relationships=destination / "relationships.jsonl",
    )
