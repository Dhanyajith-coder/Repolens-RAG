import json

from app.config import settings
from app.retrieval.vector_search import (
    create_vector_database,
    replace_repository_chunks,
    vector_search,
)


def test_embedding_model_loads_only_from_local_cache(monkeypatch):
    from app.retrieval import vector_search as vector_search_module

    received = {}

    def create_embeddings(**kwargs):
        received.update(kwargs)
        return object()

    vector_search_module.get_embeddings.cache_clear()
    monkeypatch.setattr(
        vector_search_module,
        "HuggingFaceEmbeddings",
        create_embeddings,
    )
    try:
        vector_search_module.get_embeddings()
    finally:
        vector_search_module.get_embeddings.cache_clear()

    assert received["model_name"] == settings.embedding_model_name
    assert received["model_kwargs"] == {"local_files_only": True}


def test_vector_search(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "chroma_persist_dir", tmp_path)
    create_vector_database(force_refresh=True)
    results = vector_search(
        "How does the login function authenticate a user?",
        repo_id="repo_123",
    )

    assert len(results) > 0
    assert all(r["metadata"]["repo_id"] == "repo_123" for r in results)
    assert "chunk_id" in results[0]["metadata"]
    assert "start_line" in results[0]["metadata"]


def test_vector_database_removes_chunks_not_in_selected_dataset(
    tmp_path,
    monkeypatch,
):
    first_dir = tmp_path / "first"
    selected_dir = tmp_path / "selected"
    first_dir.mkdir()
    selected_dir.mkdir()

    def chunk(chunk_id):
        return {
            "chunk_id": chunk_id,
            "repo_id": "repo_123",
            "file_path": f"src/{chunk_id}.py",
            "content": f"content for {chunk_id}",
        }

    for data_dir, chunks in (
        (first_dir, [chunk("first-chunk")]),
        (selected_dir, [chunk("active-chunk"), chunk("new-chunk")]),
    ):
        (data_dir / "chunks.jsonl").write_text(
            "".join(json.dumps(item) + "\n" for item in chunks),
            encoding="utf-8",
        )
        (data_dir / "symbols.jsonl").write_text("", encoding="utf-8")
        (data_dir / "relationships.jsonl").write_text("", encoding="utf-8")

    monkeypatch.setattr(settings, "data_dir", selected_dir)

    class FakeVectorDatabase:
        def __init__(self):
            self.deleted_ids = []
            self.added_ids = []

        def get(self, include):
            return {"ids": ["active-chunk", "stale-chunk"]}

        def delete(self, ids):
            self.deleted_ids.extend(ids)

        def add_texts(self, texts, metadatas, ids):
            self.added_ids.extend(ids)

    vector_database = FakeVectorDatabase()
    monkeypatch.setattr(
        "app.retrieval.vector_search.get_embeddings",
        lambda: object(),
    )
    monkeypatch.setattr(
        "app.retrieval.vector_search.Chroma",
        lambda **kwargs: vector_database,
    )

    create_vector_database()

    assert vector_database.deleted_ids == ["stale-chunk"]
    assert vector_database.added_ids == ["new-chunk"]


def test_repository_vector_replacement_restores_previous_vectors_on_failure():
    class FakeVectorDatabase:
        def __init__(self):
            self.records = {
                "old": ("old content", {"repo_id": "owner/repo", "chunk_id": "old"}),
                "stable": ("old stable", {"repo_id": "owner/repo", "chunk_id": "stable"}),
                "other": ("other repo", {"repo_id": "elsewhere/repo", "chunk_id": "other"}),
            }
            self.fail_next_delete = True

        def get(self, where, include):
            ids = [key for key, (_, meta) in self.records.items() if meta["repo_id"] == where["repo_id"]]
            return {
                "ids": ids,
                "documents": [self.records[key][0] for key in ids],
                "metadatas": [self.records[key][1] for key in ids],
            }

        def add_texts(self, texts, metadatas, ids):
            for text, metadata, chunk_id in zip(texts, metadatas, ids):
                self.records[chunk_id] = (text, metadata)

        def delete(self, ids):
            if self.fail_next_delete:
                self.fail_next_delete = False
                raise RuntimeError("simulated vector delete failure")
            for chunk_id in ids:
                self.records.pop(chunk_id, None)

    database = FakeVectorDatabase()
    replacement_chunks = [
        {
            "chunk_id": "stable",
            "repo_id": "owner/repo",
            "file_path": "src/main.py",
            "content": "updated stable",
        },
        {
            "chunk_id": "new",
            "repo_id": "owner/repo",
            "file_path": "src/new.py",
            "content": "new content",
        },
    ]

    import pytest

    with pytest.raises(RuntimeError, match="simulated vector delete failure"):
        replace_repository_chunks(replacement_chunks, "owner/repo", database)

    assert database.records["old"][0] == "old content"
    assert database.records["stable"][0] == "old stable"
    assert "new" not in database.records
    assert database.records["other"][0] == "other repo"
