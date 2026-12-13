
from app.retrieval.reranker import rerank_results
from app.retrieval import reranker as reranker_module


def test_reranker():
    query = "How does the login function authenticate a user?"

    results = [
        {
            "chunk_id": "chunk_001",
            "content": "def login(username, password): return authenticate(username, password)",
            "file_path": "src/auth.py"
        },
        {
            "chunk_id": "chunk_002",
            "content": "def authenticate(username, password): return verify_password(user, password)",
            "file_path": "src/auth.py"
        },
        {
            "chunk_id": "chunk_003",
            "content": "def find_user(username): return database.query(username)",
            "file_path": "src/user.py"
        }
    ]

    reranked = rerank_results(query, results)

    print("\nReranked Results:")

    for result in reranked:
        print("\nChunk:", result["chunk_id"])
        print("File:", result["file_path"])
        print("Score:", result["rerank_score"])

    assert len(reranked) > 0
    assert "rerank_score" in reranked[0]


def test_reranker_prioritizes_implementation_source_over_docs(monkeypatch):
    class FakeModel:
        def predict(self, pairs):
            return [2.4, -0.3, 0.0]

    monkeypatch.setattr(reranker_module, "get_reranker_model", lambda: FakeModel())
    results = [
        {"chunk_id": "docs", "file_path": "docs/routing.rst", "content": "Route docs."},
        {"chunk_id": "source", "file_path": "bottle.py", "content": "def route(): ..."},
        {"chunk_id": "test", "file_path": "test/test_router.py", "content": "test route"},
    ]
    ranked = rerank_results("How does route registration work?", results)
    assert [item["chunk_id"] for item in ranked] == ["source", "docs", "test"]


if __name__ == "__main__":
    test_reranker()
