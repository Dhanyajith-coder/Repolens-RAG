from app.services.token_budget import apply_token_budget, estimate_tokens


def test_estimate_tokens():
    assert estimate_tokens("") == 0
    assert estimate_tokens("a") == 1
    assert estimate_tokens("def login(): return True") >= 5


def test_apply_token_budget_limits_chunks():
    chunks = [
        {
            "chunk_id": "c1",
            "file_path": "src/a.py",
            "symbol_name": "func_a",
            "start_line": 1,
            "end_line": 5,
            "chunk_type": "code",
            "content": "x = 1\n" * 20,
        },
        {
            "chunk_id": "c2",
            "file_path": "src/b.py",
            "symbol_name": "func_b",
            "start_line": 1,
            "end_line": 5,
            "chunk_type": "code",
            "content": "y = 2\n" * 20,
        },
        {
            "chunk_id": "c3",
            "file_path": "src/c.py",
            "symbol_name": "func_c",
            "start_line": 1,
            "end_line": 5,
            "chunk_type": "code",
            "content": "z = 3\n" * 200,
        },
    ]

    selected, budget = apply_token_budget(chunks, max_tokens=110, max_chunks=5)
    assert len(selected) == 2
    assert [c["chunk_id"] for c in selected] == ["c1", "c2"]
    assert [c["citation_id"] for c in selected] == ["C1", "C2"]
    assert budget["used_tokens"] <= 110
    assert budget["chunks_dropped"] == 1


def test_apply_token_budget_truncates_oversized_first_chunk():
    huge_chunk = [
        {
            "chunk_id": "c_big",
            "file_path": "src/big.py",
            "symbol_name": "big_fn",
            "content": "line = 1\n" * 300,
        }
    ]
    selected, budget = apply_token_budget(huge_chunk, max_tokens=60)
    assert len(selected) == 1
    assert selected[0].get("truncated") is True
    assert "truncated to fit token budget" in selected[0]["content"]
    assert budget["used_tokens"] <= 60


def test_apply_token_budget_empty_and_zero():
    selected, budget = apply_token_budget([], max_tokens=500)
    assert selected == []
    assert budget["chunks_selected"] == 0

    selected_zero, _ = apply_token_budget([{"content": "abc"}], max_tokens=0)
    assert selected_zero == []
