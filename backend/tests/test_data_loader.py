import json

from app.config import PROJECT_DIR, Settings, _default_data_dir, settings
from app.retrieval.data_loader import list_repositories, load_mock_data


def test_load_mock_data():
    data = load_mock_data()

    assert len(data["chunks"]) == 12
    assert len(data["symbols"]) == 12
    assert len(data["relationships"]) == 10

    first_chunk = data["chunks"][0]
    for field in (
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
    ):
        assert field in first_chunk

    first_symbol = data["symbols"][0]
    for field in (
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
    ):
        assert field in first_symbol

    first_rel = data["relationships"][0]
    for field in (
        "relationship_id",
        "repo_id",
        "commit_sha",
        "source_symbol_id",
        "target_symbol_id",
        "relationship_type",
        "confidence",
    ):
        assert field in first_rel


def test_load_mock_data_filtered_by_repo():
    repo_data = load_mock_data(repo_id="repo_123")
    assert len(repo_data["chunks"]) == 8
    assert all(c["repo_id"] == "repo_123" for c in repo_data["chunks"])

    repos = list_repositories()
    repo_ids = [r["repo_id"] for r in repos]
    assert repo_ids == ["repo_123", "repo_456"]


def test_load_mock_data_uses_one_configured_directory_for_all_files(
    tmp_path,
    monkeypatch,
):
    repo_id = "shared-repo"
    first_dir = tmp_path / "first"
    selected_dir = tmp_path / "selected"

    for data_dir, marker in ((first_dir, "first"), (selected_dir, "selected")):
        data_dir.mkdir()
        records = {
            "chunks.jsonl": [
                {"chunk_id": f"{marker}-chunk", "repo_id": repo_id}
            ],
            "symbols.jsonl": [
                {"symbol_id": f"{marker}-symbol", "repo_id": repo_id}
            ],
            "relationships.jsonl": [
                {"relationship_id": f"{marker}-relationship", "repo_id": repo_id}
            ],
        }
        for filename, rows in records.items():
            (data_dir / filename).write_text(
                "".join(json.dumps(row) + "\n" for row in rows),
                encoding="utf-8",
            )

    monkeypatch.setattr(settings, "data_dir", selected_dir)
    data = load_mock_data(repo_id=repo_id)

    assert data["chunks"][0]["chunk_id"] == "selected-chunk"
    assert data["symbols"][0]["symbol_id"] == "selected-symbol"
    assert data["relationships"][0]["relationship_id"] == "selected-relationship"


def test_data_dir_can_be_selected_from_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))

    configured = Settings(_env_file=None)

    assert configured.data_dir == tmp_path


def test_default_data_dir_prefers_combined_export_when_present(tmp_path):
    combined_dir = tmp_path / "integration_output_combined"
    combined_dir.mkdir()
    (tmp_path / "backend" / "data").mkdir(parents=True)

    assert _default_data_dir(tmp_path) == combined_dir.resolve()


def test_default_data_dir_falls_back_to_backend_data(tmp_path):
    fallback_dir = tmp_path / "backend" / "data"
    fallback_dir.mkdir(parents=True)

    assert _default_data_dir(tmp_path) == fallback_dir.resolve()


def test_relative_data_dir_resolves_from_repository_root(monkeypatch):
    monkeypatch.setenv("DATA_DIR", "integration_output_combined")

    configured = Settings(_env_file=None)

    assert configured.data_dir == (PROJECT_DIR / "integration_output_combined").resolve()
