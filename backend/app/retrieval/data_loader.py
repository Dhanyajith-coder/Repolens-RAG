import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import settings


def get_data_dir() -> Path:
    """Return the configured directory containing JSONL data files."""
    return Path(settings.data_dir)


def load_jsonl(filename: str, data_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Load records from a JSONL file."""
    base_dir = Path(data_dir) if data_dir is not None else get_data_dir()
    file_path = base_dir / filename
    if not file_path.exists():
        raise FileNotFoundError(f"Data file not found: {file_path}")

    records: List[Dict[str, Any]] = []
    with open(file_path, "r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if line.strip():
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError as error:
                    raise ValueError(
                        f"Invalid JSON in {filename}, line {line_number}: {error}"
                    ) from error

    return records


def load_mock_data(
    repo_id: Optional[str] = None, data_dir: Optional[Path] = None
) -> Dict[str, List[Dict[str, Any]]]:
    """Load chunks, symbols, and relationships, optionally filtered by repo_id."""
    selected_dir = Path(data_dir) if data_dir is not None else get_data_dir()
    chunks = load_jsonl("chunks.jsonl", data_dir=selected_dir)
    symbols = load_jsonl("symbols.jsonl", data_dir=selected_dir)
    relationships = load_jsonl("relationships.jsonl", data_dir=selected_dir)

    if repo_id:
        chunks = [c for c in chunks if c.get("repo_id") == repo_id]
        symbols = [s for s in symbols if s.get("repo_id") == repo_id]
        relationships = [r for r in relationships if r.get("repo_id") == repo_id]

    return {
        "chunks": chunks,
        "symbols": symbols,
        "relationships": relationships,
    }


def list_repositories(data_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    """List distinct repositories available in the dataset with summary counts."""
    data = load_mock_data(data_dir=data_dir)
    repos: Dict[str, Dict[str, Any]] = {}

    for chunk in data["chunks"]:
        rid = chunk["repo_id"]
        entry = repos.setdefault(
            rid,
            {
                "repo_id": rid,
                "commit_sha": chunk.get("commit_sha", ""),
                "chunk_count": 0,
                "symbol_count": 0,
                "relationship_count": 0,
                "files": set(),
            },
        )
        entry["chunk_count"] += 1
        if chunk.get("file_path"):
            entry["files"].add(chunk["file_path"])

    for symbol in data["symbols"]:
        rid = symbol["repo_id"]
        entry = repos.setdefault(
            rid,
            {
                "repo_id": rid,
                "commit_sha": symbol.get("commit_sha", ""),
                "chunk_count": 0,
                "symbol_count": 0,
                "relationship_count": 0,
                "files": set(),
            },
        )
        entry["symbol_count"] += 1
        if symbol.get("file_path"):
            entry["files"].add(symbol["file_path"])

    for rel in data["relationships"]:
        rid = rel["repo_id"]
        if rid in repos:
            repos[rid]["relationship_count"] += 1

    result: List[Dict[str, Any]] = []
    for entry in repos.values():
        files = sorted(entry.pop("files"))
        entry["file_count"] = len(files)
        entry["files"] = files
        result.append(entry)

    return sorted(result, key=lambda item: item["repo_id"])
