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
