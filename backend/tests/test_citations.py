from app.services.citations import build_citations, validate_citations


def test_citations_exclude_whitespace_only_ast_boundary_lines():
    evidence = {
        "chunk_id": "chunk_boundary",
        "repo_id": "repo_123",
        "file_path": "src/app.py",
        "start_line": 10,
        "end_line": 14,
        "content": "\n    def run():\n        return True\n    ",
    }
    citation = build_citations([evidence])[0]

    assert (citation["start_line"], citation["end_line"]) == (11, 12)
    result = validate_citations(
        "run returns true [C1]",
        [citation],
        evidence_chunks=[evidence],
        repo_id="repo_123",
    )
    assert result["valid"] is True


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
        evidence_chunks=[{
            "chunk_id": "chunk_001",
            "repo_id": "repo_123",
            "file_path": "src/auth.py",
            "start_line": 1,
            "end_line": 2,
            "content": "def login(): return authenticate()",
        }],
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
        evidence_chunks=[{
            "chunk_id": "chunk_001",
            "repo_id": "repo_a",
            "file_path": "src/auth.py",
            "start_line": 1,
            "end_line": 2,
            "content": "def login(): return authenticate()",
        }],
        repo_id="repo_b",
    )
    assert result["valid"] is False
    assert any(issue["type"] == "repository_mismatch" for issue in result["issues"])


def test_validate_citations_rejects_citation_id_mapped_to_another_file():
    evidence = [
        {
            "chunk_id": "chunk_auth",
            "repo_id": "repo_123",
            "file_path": "src/auth.py",
            "start_line": 1,
            "end_line": 3,
            "content": "def login(user): authenticate(user)",
        }
    ]
    citations = build_citations(
        [
            {
                **evidence[0],
                "citation_id": "C1",
            }
        ]
    )
    citations[0]["file_path"] = "src/billing.py"

    result = validate_citations(
        "Login authenticates the user in src/billing.py:1-3 [C1].",
        citations,
        evidence_chunks=evidence,
        repo_id="repo_123",
    )

    assert result["valid"] is False
    assert any(issue["type"] == "citation_chunk_mismatch" for issue in result["issues"])


def test_validate_citations_rejects_mixed_supported_and_unsupported_claims():
    evidence = {
        "chunk_id": "chunk_auth",
        "repo_id": "repo_123",
        "file_path": "src/auth.py",
        "start_line": 1,
        "end_line": 3,
        "content": "def login(user): authenticate(user)",
    }
    citations = build_citations([{**evidence, "citation_id": "C1"}])

    result = validate_citations(
        "Login authenticates the user and writes payment records to S3 [C1].",
        citations,
        evidence_chunks=[evidence],
        repo_id="repo_123",
    )

    assert result["valid"] is False
    assert any(issue["type"] == "unsupported_claim" for issue in result["issues"])


def test_file_line_reference_must_follow_its_own_citation_marker():
    evidence = [
        {
            "chunk_id": "chunk_auth",
            "repo_id": "repo_123",
            "file_path": "src/auth.py",
            "start_line": 1,
            "end_line": 3,
            "content": "def login(user): authenticate(user)",
        },
        {
            "chunk_id": "chunk_billing",
            "repo_id": "repo_123",
            "file_path": "src/billing.py",
            "start_line": 4,
            "end_line": 6,
            "content": "def charge(invoice): process_payment(invoice)",
        },
    ]
    citations = build_citations(evidence)

    result = validate_citations(
        "Login authenticates users in src/auth.py:1-3 [C1], and charges invoices in src/billing.py:4-6 [C1] [C2].",
        citations,
        evidence_chunks=evidence,
        repo_id="repo_123",
    )

    assert result["valid"] is False
    assert any(issue["type"] == "citation_file_mismatch" for issue in result["issues"])
