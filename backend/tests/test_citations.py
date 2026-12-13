from app.services.citations import build_citations, validate_citations


def test_build_and_validate_citations_success():
    chunks = [
        {
            "citation_id": "C1",
            "chunk_id": "chunk_001",
            "repo_id": "repo_123",
            "file_path": "src/auth.py",
            "symbol_name": "login",
            "start_line": 1,
            "end_line": 8,
            "chunk_type": "code",
            "content": "def login(username, password): return True",
        }
    ]
    citations = build_citations(chunks)
    assert len(citations) == 1
    assert citations[0]["citation_id"] == "C1"
    assert citations[0]["file_path"] == "src/auth.py"

    answer = "The login flow starts in `login` at src/auth.py:1-8 [C1]."
    validation = validate_citations(answer, citations)
    assert validation["valid"] is True
    assert validation["referenced"] == ["C1"]
    assert validation["issues"] == []


def test_validate_citations_catches_errors_and_warnings():
    citations = [
        {
            "citation_id": "C1",
            "chunk_id": "chunk_001",
            "repo_id": "repo_123",
            "file_path": "src/auth.py",
            "symbol_name": "login",
            "start_line": 1,
            "end_line": 8,
            "chunk_type": "code",
            "excerpt": "def login(): ...",
        }
    ]

    bad_tag = validate_citations("See [C99] for details.", citations)
    assert bad_tag["valid"] is False
    assert any(i["type"] == "unknown_citation" for i in bad_tag["issues"])

    bad_file = validate_citations("See src/nonexistent.py:1-4.", citations)
    assert bad_file["valid"] is False
    assert any(i["type"] == "unknown_file" for i in bad_file["issues"])

    bad_lines = validate_citations("See src/auth.py:40-50.", citations)
    assert bad_lines["valid"] is False
    assert any(i["type"] == "line_out_of_range" for i in bad_lines["issues"])

    no_cite = validate_citations("It logs the user in.", citations)
    assert no_cite["valid"] is False
    assert any(i["type"] == "no_citations" and i["severity"] == "error" for i in no_cite["issues"])


def test_validate_citations_rejects_claim_without_lexical_source_support():
    citation = build_citations(
        [
            {
                "citation_id": "C1",
                "chunk_id": "chunk_001",
                "repo_id": "repo_123",
                "file_path": "src/auth.py",
                "start_line": 1,
                "end_line": 2,
                "content": "def login(): return authenticate()",
            }
        ]
    )
    result = validate_citations(
        "Login deletes payment records [C1].",
        citation,
        evidence_chunks=[{"chunk_id": "chunk_001", "content": "def login(): return authenticate()"}],
        repo_id="repo_123",
    )
    assert result["valid"] is False
    assert any(issue["type"] == "unsupported_claim" for issue in result["issues"])


def test_validate_citations_rejects_cross_repository_source():
    citation = build_citations(
        [
            {
                "citation_id": "C1",
                "chunk_id": "chunk_001",
                "repo_id": "repo_a",
                "file_path": "src/auth.py",
                "start_line": 1,
                "end_line": 2,
                "content": "def login(): return authenticate()",
            }
        ]
    )
    result = validate_citations(
        "Login calls authenticate [C1].",
        citation,
        evidence_chunks=[{"chunk_id": "chunk_001", "content": "def login(): return authenticate()"}],
        repo_id="repo_b",
    )
    assert result["valid"] is False
    assert any(issue["type"] == "repository_mismatch" for issue in result["issues"])
