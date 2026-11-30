from app.services.context_builder import build_context, build_context_with_metadata


def test_build_context():
    search_results = [
        {
            "chunk_id": "chunk_001",
            "file_path": "src/auth.py",
            "symbol_name": "login",
            "start_line": 1,
            "end_line": 8,
            "chunk_type": "code",
            "content": "def login(username, password): return True",
        },
        {
            "chunk_id": "chunk_002",
            "file_path": "src/user.py",
            "symbol_name": "find_user",
            "start_line": 1,
            "end_line": 6,
            "chunk_type": "code",
            "content": "def find_user(username): return database.query(username)",
        },
    ]

    context = build_context(search_results)

    assert "[C1] File: src/auth.py" in context
    assert "Lines: 1-8" in context
    assert "login" in context
    assert "[C2] File: src/user.py" in context
    assert "Lines: 1-6" in context
    assert "find_user" in context


def test_build_context_with_graph_and_budget():
    search_results = [
        {
            "chunk_id": "chunk_001",
            "file_path": "src/auth.py",
            "symbol_name": "login",
            "start_line": 1,
            "end_line": 8,
            "chunk_type": "code",
            "content": "def login(): pass",
        }
    ]
    graph_symbols = [
        {
            "symbol_name": "authenticate",
            "symbol_type": "function",
            "file_path": "src/auth.py",
            "start_line": 10,
            "end_line": 16,
            "distance": 1,
        }
    ]

    result = build_context_with_metadata(
        search_results, max_tokens=500, graph_symbols=graph_symbols
    )
    assert "Related Symbols (Dependency Graph):" in result["context"]
    assert "authenticate (function) at [src/auth.py:10-16]" in result["context"]
    assert result["budget"]["chunks_selected"] == 1
    assert result["budget"]["used_tokens"] <= 500
    assert len(result["citations"]) == 1
    assert result["citations"][0]["citation_id"] == "C1"
