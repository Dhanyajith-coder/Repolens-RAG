
from app.retrieval.reranker import rerank_results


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


if __name__ == "__main__":
    test_reranker()
