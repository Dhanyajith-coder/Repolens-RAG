import json
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import settings

INDEXED_REPOSITORY_METADATA_FILE = "repository.json"
_INDEXED_DATA_FILES = ("chunks.jsonl", "symbols.jsonl", "relationships.jsonl")


def get_data_dir() -> Path:
    """Return the configured directory containing JSONL data files."""
    return Path(settings.data_dir)


def get_indexed_repository_dir(repo_id: str) -> Path:
    """Return the isolated persistent directory for an ingested repository."""
    digest = hashlib.sha256(repo_id.encode("utf-8")).hexdigest()
    root = Path(settings.indexed_repositories_dir)
    legacy_path = root / digest
    # Keep existing full-length hash indexes addressable while using a shorter
    # 96-bit directory key for new indexes on Windows' default MAX_PATH setups.
    if legacy_path.exists():
        return legacy_path
    return root / digest[:24]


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


def _load_indexed_repositories() -> Dict[str, Dict[str, Any]]:
    root = Path(settings.indexed_repositories_dir)
    if not root.exists():
        return {}
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"Indexed repository path is not a directory: {root}")

    repositories: Dict[str, Dict[str, Any]] = {}
    for repository_dir in sorted(root.iterdir()):
        if repository_dir.is_symlink():
            raise ValueError(
                f"Indexed repository path must not be a symbolic link: {repository_dir}"
            )
        if not repository_dir.is_dir() or repository_dir.name.startswith("."):
            continue

        metadata_path = repository_dir / INDEXED_REPOSITORY_METADATA_FILE
        if not metadata_path.is_file():
            continue
        with metadata_path.open("r", encoding="utf-8") as metadata_file:
            metadata = json.load(metadata_file)
        if not isinstance(metadata, dict):
            raise ValueError(f"Invalid repository metadata: {metadata_path}")

        repo_id = metadata.get("repo_id")
        if not isinstance(repo_id, str) or not repo_id.strip():
            raise ValueError(f"Repository metadata has no valid repo_id: {metadata_path}")
        if repository_dir != get_indexed_repository_dir(repo_id):
            raise ValueError(f"Repository metadata path does not match repo_id: {metadata_path}")
        if repo_id in repositories:
            raise ValueError(f"Duplicate indexed repository metadata for {repo_id!r}")

        repositories[repo_id] = {
            "metadata": metadata,
            "data": {
                filename.removesuffix(".jsonl"): load_jsonl(
                    filename,
                    data_dir=repository_dir,
                )
                for filename in _INDEXED_DATA_FILES
            },
        }
    return repositories


def load_mock_data(
    repo_id: Optional[str] = None, data_dir: Optional[Path] = None
) -> Dict[str, List[Dict[str, Any]]]:
    """Load chunks, symbols, and relationships, optionally filtered by repo_id."""
    selected_dir = Path(data_dir) if data_dir is not None else get_data_dir()
    data = {
        filename.removesuffix(".jsonl"): load_jsonl(filename, data_dir=selected_dir)
        for filename in _INDEXED_DATA_FILES
    }

    if data_dir is None:
        indexed_repositories = _load_indexed_repositories()
        indexed_repo_ids = set(indexed_repositories)
        for records in data.values():
            records[:] = [
                record for record in records if record.get("repo_id") not in indexed_repo_ids
            ]
        for repository in indexed_repositories.values():
            for record_type, records in repository["data"].items():
                data[record_type].extend(records)

    if repo_id:
        for records in data.values():
            records[:] = [record for record in records if record.get("repo_id") == repo_id]

    return data


def list_repositories(data_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    """List distinct repositories available in the dataset with summary counts."""
    data = load_mock_data(data_dir=data_dir)
    indexed_metadata = (
        {
            repo_id: item["metadata"]
            for repo_id, item in _load_indexed_repositories().items()
        }
        if data_dir is None
        else {}
    )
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
        metadata = indexed_metadata.get(entry["repo_id"])
        if metadata and isinstance(metadata.get("repo_url"), str):
            entry["url"] = metadata["repo_url"]
        result.append(entry)

    return sorted(result, key=lambda item: item["repo_id"])
