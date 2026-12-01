
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


CHUNK_REQUIRED_FIELDS = {
    "chunk_id", "repo_id", "commit_sha", "blob_sha",
    "file_path", "symbol_name", "start_line", "end_line",
    "chunk_type", "content",
}

SYMBOL_REQUIRED_FIELDS = {
    "symbol_id", "repo_id", "commit_sha", "blob_sha",
    "file_path", "symbol_name", "qualified_name",
    "symbol_type", "start_line", "end_line",
}

RELATIONSHIP_REQUIRED_FIELDS = {
    "relationship_id", "repo_id", "commit_sha",
    "source_symbol_id", "target_symbol_id",
    "relationship_type", "confidence",
}

CHUNK_TYPES = {"code", "doc", "config"}
SYMBOL_TYPES = {"function", "class", "method", "interface", "module"}
RELATIONSHIP_TYPES = {
    "imports", "calls", "inherits", "contains", "references"
}
CONFIDENCE_VALUES = {"resolved", "ambiguous", "unresolved"}

STRING_FIELDS = {
    "chunk": {
        "chunk_id", "repo_id", "commit_sha", "blob_sha",
        "file_path", "content",
    },
    "symbol": {
        "symbol_id", "repo_id", "commit_sha", "blob_sha",
        "file_path", "symbol_name", "qualified_name",
    },
    "relationship": {
        "relationship_id", "repo_id", "commit_sha",
        "source_symbol_id",
    },
}


def _error(record_type: str, record_number: int, field: str, message: str) -> str:
    return (
        f"{record_type} record {record_number}: invalid field '{field}' "
        f"- {message}"
    )


def _check_required_fields(
    records: Iterable[Dict[str, Any]],
    required_fields: set,
    record_type: str,
    errors: List[str],
) -> None:
    for index, record in enumerate(records, start=1):
        missing = sorted(required_fields - set(record.keys()))
        if missing:
            errors.append(
                f"{record_type} record {index}: missing fields {missing}"
            )


def _check_string_fields(
    records: Iterable[Dict[str, Any]],
    fields: set,
    record_type: str,
    errors: List[str],
) -> None:
    for index, record in enumerate(records, start=1):
        for field in sorted(fields):
            if field not in record:
                continue
            value = record[field]
            if not isinstance(value, str) or not value.strip():
                errors.append(
                    _error(record_type, index, field, "must be a non-empty string")
                )


def _check_line_numbers(
    records: Iterable[Dict[str, Any]],
    record_type: str,
    errors: List[str],
) -> None:
    for index, record in enumerate(records, start=1):
        for field in ("start_line", "end_line"):
            if field not in record:
                continue
            value = record[field]
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                errors.append(
                    _error(record_type, index, field, "must be a positive integer")
                )

        start_line = record.get("start_line")
        end_line = record.get("end_line")
        if (
            isinstance(start_line, int)
            and not isinstance(start_line, bool)
            and isinstance(end_line, int)
            and not isinstance(end_line, bool)
            and end_line < start_line
        ):
            errors.append(
                _error(
                    record_type,
                    index,
                    "end_line",
                    "must not be less than start_line",
                )
            )


def validate_records(
    chunks: List[Dict[str, Any]],
    symbols: List[Dict[str, Any]],
    relationships: List[Dict[str, Any]],
) -> List[str]:
    """Validate RepoLens JSONL records against the shared data contract."""
    errors: List[str] = []

    _check_required_fields(chunks, CHUNK_REQUIRED_FIELDS, "Chunk", errors)
    _check_required_fields(symbols, SYMBOL_REQUIRED_FIELDS, "Symbol", errors)
    _check_required_fields(
        relationships, RELATIONSHIP_REQUIRED_FIELDS, "Relationship", errors
    )
    _check_string_fields(chunks, STRING_FIELDS["chunk"], "Chunk", errors)
    _check_string_fields(symbols, STRING_FIELDS["symbol"], "Symbol", errors)
    _check_string_fields(
        relationships, STRING_FIELDS["relationship"], "Relationship", errors
    )
    _check_line_numbers(chunks, "Chunk", errors)
    _check_line_numbers(symbols, "Symbol", errors)

    chunk_ids: set = set()
    for index, chunk in enumerate(chunks, start=1):
        chunk_id = chunk.get("chunk_id")
        if isinstance(chunk_id, str) and chunk_id:
            if chunk_id in chunk_ids:
                errors.append(
                    _error("Chunk", index, "chunk_id", f"duplicate ID '{chunk_id}'")
                )
            chunk_ids.add(chunk_id)

        chunk_type = chunk.get("chunk_type")
        if chunk_type not in CHUNK_TYPES:
            errors.append(
                _error("Chunk", index, "chunk_type", f"must be one of {sorted(CHUNK_TYPES)}")
            )

        symbol_name = chunk.get("symbol_name")
        if chunk_type == "code":
            if not isinstance(symbol_name, str) or not symbol_name.strip():
                errors.append(
                    _error(
                        "Chunk",
                        index,
                        "symbol_name",
                        "must be a non-empty string for code chunks",
                    )
                )
        elif chunk_type in {"doc", "config"} and symbol_name is not None:
            if not isinstance(symbol_name, str):
                errors.append(
                    _error(
                        "Chunk",
                        index,
                        "symbol_name",
                        "must be null or a string",
                    )
                )

    symbol_ids: Dict[str, Dict[str, Any]] = {}
    for index, symbol in enumerate(symbols, start=1):
        symbol_id = symbol.get("symbol_id")
        if isinstance(symbol_id, str) and symbol_id:
            if symbol_id in symbol_ids:
                errors.append(
                    _error("Symbol", index, "symbol_id", f"duplicate ID '{symbol_id}'")
                )
            else:
                symbol_ids[symbol_id] = symbol

        symbol_type = symbol.get("symbol_type")
        if symbol_type not in SYMBOL_TYPES:
            errors.append(
                _error(
                    "Symbol",
                    index,
                    "symbol_type",
                    f"must be one of {sorted(SYMBOL_TYPES)}",
                )
            )

        symbol_name = symbol.get("symbol_name")
        if not isinstance(symbol_name, str) or not symbol_name.strip():
            errors.append(
                _error(
                    "Symbol",
                    index,
                    "symbol_name",
                    "must be a non-empty string",
                )
            )

    relationship_ids: set = set()
    for index, relationship in enumerate(relationships, start=1):
        relationship_id = relationship.get("relationship_id")
        if isinstance(relationship_id, str) and relationship_id:
            if relationship_id in relationship_ids:
                errors.append(
                    _error(
                        "Relationship",
                        index,
                        "relationship_id",
                        f"duplicate ID '{relationship_id}'",
                    )
                )
            relationship_ids.add(relationship_id)

        relationship_type = relationship.get("relationship_type")
        if relationship_type not in RELATIONSHIP_TYPES:
            errors.append(
                _error(
                    "Relationship",
                    index,
                    "relationship_type",
                    f"must be one of {sorted(RELATIONSHIP_TYPES)}",
                )
            )

        confidence = relationship.get("confidence")
        if confidence not in CONFIDENCE_VALUES:
            errors.append(
                _error(
                    "Relationship",
                    index,
                    "confidence",
                    f"must be one of {sorted(CONFIDENCE_VALUES)}",
                )
            )

        source_id = relationship.get("source_symbol_id")
        source = symbol_ids.get(source_id)
        if not isinstance(source_id, str) or not source_id:
            errors.append(
                _error(
                    "Relationship",
                    index,
                    "source_symbol_id",
                    "must be a non-empty string",
                )
            )
        elif source is None:
            errors.append(
                _error(
                    "Relationship",
                    index,
                    "source_symbol_id",
                    f"symbol '{source_id}' does not exist",
                )
            )

        target_id = relationship.get("target_symbol_id")
        target = symbol_ids.get(target_id) if isinstance(target_id, str) else None

        if confidence == "unresolved":
            if target_id is not None:
                errors.append(
                    _error(
                        "Relationship",
                        index,
                        "target_symbol_id",
                        "must be null for unresolved relationships",
                    )
                )
        elif confidence in {"resolved", "ambiguous"}:
            if target_id is None:
                errors.append(
                    _error(
                        "Relationship",
                        index,
                        "target_symbol_id",
                        f"must reference a symbol for {confidence} relationships",
                    )
                )
            elif target is None:
                errors.append(
                    _error(
                        "Relationship",
                        index,
                        "target_symbol_id",
                        f"symbol '{target_id}' does not exist",
                    )
                )

        if target_id is not None and not isinstance(target_id, str):
            errors.append(
                _error(
                    "Relationship",
                    index,
                    "target_symbol_id",
                    "must be null or a string",
                )
            )

        relationship_repo = relationship.get("repo_id")
        relationship_commit = relationship.get("commit_sha")
        if source is not None:
            if relationship_repo != source.get("repo_id"):
                errors.append(
                    _error(
                        "Relationship",
                        index,
                        "repo_id",
                        "must match the source symbol repo_id",
                    )
                )
            if relationship_commit != source.get("commit_sha"):
                errors.append(
                    _error(
                        "Relationship",
                        index,
                        "commit_sha",
                        "must match the source symbol commit_sha",
                    )
                )
        if target is not None:
            if relationship_repo != target.get("repo_id"):
                errors.append(
                    _error(
                        "Relationship",
                        index,
                        "repo_id",
                        "must match the target symbol repo_id",
                    )
                )
            if relationship_commit != target.get("commit_sha"):
                errors.append(
                    _error(
                        "Relationship",
                        index,
                        "commit_sha",
                        "must match the target symbol commit_sha",
                    )
                )

    return errors


def _load_jsonl(path: Path) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Invalid JSON in {path.name}, line {line_number}: {error}"
                ) from error
            if not isinstance(record, dict):
                raise ValueError(
                    f"{path.name} record {line_number}: expected a JSON object"
                )
            records.append(record)
    return records


def validate_jsonl_files(
    chunks_path: Optional[Path] = None,
    symbols_path: Optional[Path] = None,
    relationships_path: Optional[Path] = None,
) -> List[str]:
    """Load and validate the three Team 1 JSONL contract files."""
    base_dir = Path(__file__).resolve().parents[2] / "data"
    chunk_file = Path(chunks_path) if chunks_path is not None else base_dir / "chunks.jsonl"
    symbol_file = (
        Path(symbols_path) if symbols_path is not None else base_dir / "symbols.jsonl"
    )
    relationship_file = (
        Path(relationships_path)
        if relationships_path is not None
        else base_dir / "relationships.jsonl"
    )

    return validate_records(
        _load_jsonl(chunk_file),
        _load_jsonl(symbol_file),
        _load_jsonl(relationship_file),
    )
