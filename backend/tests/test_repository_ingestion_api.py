from contextlib import contextmanager
from pathlib import Path

from git import Actor, Repo
from fastapi.testclient import TestClient

from app.cache import metadata_cache
from app.main import app
from app.services import repository_ingestion


def _create_python_repository(path: Path) -> Repo:
    repository = Repo.init(path)
    source_path = path / "src" / "service.py"
    source_path.parent.mkdir(parents=True)
    source_path.write_text(
        "def authenticate(user):\n    return user\n",
        encoding="utf-8",
    )
    repository.index.add(["src/service.py"])
    actor = Actor("RepoLens Test", "test@example.invalid")
    repository.index.commit(
        "Add authentication function",
        author=actor,
        committer=actor,
    )
    return repository


def test_ingestion_indexes_repository_for_existing_repository_apis(
    tmp_path,
    monkeypatch,
):
    source_repository = _create_python_repository(tmp_path / "source")

    def fake_clone(validated_repo, **kwargs):
        assert validated_repo.canonical_url == "https://github.com/test-org/test-repo"
        assert kwargs.get("commit_sha") is None
        return _repository_context(source_repository)

    monkeypatch.setattr(
        repository_ingestion,
        "clone_repository",
        fake_clone,
    )
    indexed_chunks = []
    monkeypatch.setattr(
        repository_ingestion,
        "replace_repository_chunks",
        lambda chunks, repo_id: indexed_chunks.extend(chunks) or len(chunks),
    )
    metadata_cache.clear()

    client = TestClient(app)
    response = client.post(
        "/api/repos/ingest",
        json={"repo_url": "https://github.com/test-org/test-repo", "ref": None},
    )

    assert response.status_code == 201
    result = response.json()
    assert result["repository"]["repo_id"] == "test-org/test-repo"
    assert result["repository"]["url"] == "https://github.com/test-org/test-repo"
    assert indexed_chunks

    listed = client.get("/api/repos")
    assert listed.status_code == 200
    assert any(
        item["repo_id"] == "test-org/test-repo"
        for item in listed.json()["repositories"]
    )

    files = client.get("/api/repos/test-org/test-repo/files")
    assert files.status_code == 200
    assert files.json()["files"][0]["file_path"] == "src/service.py"

    graph = client.get("/api/repos/test-org/test-repo/graph")
    assert graph.status_code == 200
    assert graph.json()["nodes"]


def test_reingestion_replaces_vectors_for_the_same_repository(tmp_path, monkeypatch):
    source_repository = _create_python_repository(tmp_path / "source")
    monkeypatch.setattr(
        repository_ingestion,
        "clone_repository",
        lambda *args, **kwargs: _repository_context(source_repository),
    )
    indexed_chunks = []
    monkeypatch.setattr(
        repository_ingestion,
        "replace_repository_chunks",
        lambda chunks, repo_id: indexed_chunks.append((repo_id, chunks)) or len(chunks),
    )
    client = TestClient(app)
    request = {"repo_url": "https://github.com/test-org/test-retry", "ref": None}

    first = client.post("/api/repos/ingest", json=request)
    second = client.post("/api/repos/ingest", json=request)

    assert first.status_code == second.status_code == 201
    assert [repo_id for repo_id, _ in indexed_chunks] == [
        "test-org/test-retry",
        "test-org/test-retry",
    ]


def test_failed_publication_restores_the_previous_repository(tmp_path, monkeypatch):
    from app.services import repository_ingestion as module

    repository_dir = tmp_path / "indexed" / "repo"
    repository_dir.mkdir(parents=True)
    (repository_dir / "chunks.jsonl").write_text("previous-index\n", encoding="utf-8")
    staging_dir = tmp_path / "indexed" / "staging"
    staging_dir.mkdir()
    (staging_dir / "chunks.jsonl").write_text("new-index\n", encoding="utf-8")

    real_replace = module.os.replace
    failed = False

    def fail_new_publish_once(source, destination):
        nonlocal failed
        if Path(source) == staging_dir and Path(destination) == repository_dir and not failed:
            failed = True
            raise OSError("simulated publication failure")
        return real_replace(source, destination)

    monkeypatch.setattr(module.os, "replace", fail_new_publish_once)

    import pytest

    with pytest.raises(OSError, match="simulated publication failure"):
        module._publish_staged_repository(staging_dir, repository_dir)

    assert (repository_dir / "chunks.jsonl").read_text(encoding="utf-8") == "previous-index\n"
    assert (staging_dir / "chunks.jsonl").read_text(encoding="utf-8") == "new-index\n"


def test_ingestion_rejects_non_github_urls_before_cloning(monkeypatch):
    def fail_if_cloned(*args, **kwargs):
        raise AssertionError(f"Unexpected clone call: {args!r} {kwargs!r}")

    monkeypatch.setattr(repository_ingestion, "clone_repository", fail_if_cloned)
    response = TestClient(app).post(
        "/api/repos/ingest",
        json={"repo_url": "http://127.0.0.1/private"},
    )

    assert response.status_code == 422
    assert "HTTPS GitHub" in response.json()["detail"]


@contextmanager
def _repository_context(repository: Repo):
    yield repository
