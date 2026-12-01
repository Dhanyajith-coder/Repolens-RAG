from copy import deepcopy

from app.retrieval.data_loader import load_mock_data
from app.retrieval.schema_validator import validate_records


def valid_data():
    return {
        "chunks": [
            {
                "chunk_id": "chunk_1",
                "repo_id": "repo_1",
                "commit_sha": "commit_1",
                "blob_sha": "blob_1",
                "file_path": "src/example.py",
                "symbol_name": "example",
                "start_line": 1,
                "end_line": 5,
                "chunk_type": "code",
                "content": "def example(): pass",
            }
        ],
        "symbols": [
            {
                "symbol_id": "symbol_1",
                "repo_id": "repo_1",
                "commit_sha": "commit_1",
                "blob_sha": "blob_1",
                "file_path": "src/example.py",
                "symbol_name": "example",
                "qualified_name": "src.example.example",
                "symbol_type": "function",
                "start_line": 1,
                "end_line": 5,
            }
        ],
        "relationships": [],
    }


def test_valid_contract_accepts_mock_data():
    data = load_mock_data()

    assert validate_records(
        data["chunks"],
        data["symbols"],
        data["relationships"],
    ) == []


def test_missing_required_field_is_reported():
    data = valid_data()
    del data["symbols"][0]["qualified_name"]

    errors = validate_records(data["chunks"], data["symbols"], data["relationships"])

    assert any("Symbol record 1" in error for error in errors)
    assert any("qualified_name" in error for error in errors)


def test_invalid_chunk_type_is_reported():
    data = valid_data()
    data["chunks"][0]["chunk_type"] = "binary"

    errors = validate_records(data["chunks"], data["symbols"], data["relationships"])

    assert any("Chunk record 1" in error and "chunk_type" in error for error in errors)


def test_duplicate_chunk_and_symbol_ids_are_reported():
    data = valid_data()
    data["chunks"].append(deepcopy(data["chunks"][0]))
    data["symbols"].append(deepcopy(data["symbols"][0]))

    errors = validate_records(data["chunks"], data["symbols"], data["relationships"])

    assert any("Chunk record 2" in error and "duplicate" in error for error in errors)
    assert any("Symbol record 2" in error and "duplicate" in error for error in errors)


def test_duplicate_relationship_id_is_reported():
    data = valid_data()
    relationship = {
        "relationship_id": "rel_1",
        "repo_id": "repo_1",
        "commit_sha": "commit_1",
        "source_symbol_id": "symbol_1",
        "target_symbol_id": "symbol_1",
        "relationship_type": "references",
        "confidence": "resolved",
    }
    data["relationships"] = [relationship, deepcopy(relationship)]

    errors = validate_records(data["chunks"], data["symbols"], data["relationships"])

    assert any(
        "Relationship record 2" in error
        and "relationship_id" in error
        and "duplicate" in error
        for error in errors
    )


def test_invalid_field_types_and_line_numbers_are_reported():
    data = valid_data()
    data["chunks"][0]["start_line"] = True
    data["chunks"][0]["end_line"] = 0
    data["symbols"][0]["qualified_name"] = 42

    errors = validate_records(data["chunks"], data["symbols"], data["relationships"])

    assert any("Chunk record 1" in error and "start_line" in error for error in errors)
    assert any("Chunk record 1" in error and "end_line" in error for error in errors)
    assert any("Symbol record 1" in error and "qualified_name" in error for error in errors)


def test_end_line_must_not_be_less_than_start_line():
    data = valid_data()
    data["chunks"][0]["start_line"] = 10
    data["chunks"][0]["end_line"] = 9

    errors = validate_records(data["chunks"], data["symbols"], data["relationships"])

    assert any("Chunk record 1" in error and "end_line" in error for error in errors)


def test_code_chunk_requires_symbol_name_but_doc_config_can_be_null():
    data = valid_data()
    data["chunks"][0]["symbol_name"] = None

    errors = validate_records(data["chunks"], data["symbols"], data["relationships"])
    assert any("symbol_name" in error for error in errors)

    data["chunks"][0]["chunk_type"] = "doc"
    data["chunks"][0]["symbol_name"] = None
    assert validate_records(
        data["chunks"], data["symbols"], data["relationships"]
    ) == []


def test_unresolved_relationship_requires_null_target():
    data = valid_data()
    data["relationships"] = [
        {
            "relationship_id": "rel_1",
            "repo_id": "repo_1",
            "commit_sha": "commit_1",
            "source_symbol_id": "symbol_1",
            "target_symbol_id": None,
            "relationship_type": "calls",
            "confidence": "unresolved",
        }
    ]

    assert validate_records(
        data["chunks"], data["symbols"], data["relationships"]
    ) == []

    data["relationships"][0]["target_symbol_id"] = "symbol_1"
    errors = validate_records(data["chunks"], data["symbols"], data["relationships"])
    assert any("target_symbol_id" in error and "unresolved" in error for error in errors)


def test_invalid_source_target_references_are_reported():
    data = valid_data()
    data["relationships"] = [
        {
            "relationship_id": "rel_1",
            "repo_id": "repo_1",
            "commit_sha": "commit_1",
            "source_symbol_id": "missing_source",
            "target_symbol_id": "missing_target",
            "relationship_type": "references",
            "confidence": "resolved",
        }
    ]

    errors = validate_records(data["chunks"], data["symbols"], data["relationships"])

    assert any("source_symbol_id" in error and "does not exist" in error for error in errors)
    assert any("target_symbol_id" in error and "does not exist" in error for error in errors)


def test_valid_ambiguous_relationship_with_candidate_target_passes():
    data = valid_data()
    data["symbols"].append(
        {
            "symbol_id": "symbol_2",
            "repo_id": "repo_1",
            "commit_sha": "commit_1",
            "blob_sha": "blob_1",
            "file_path": "src/example.py",
            "symbol_name": "other",
            "qualified_name": "src.example.other",
            "symbol_type": "function",
            "start_line": 6,
            "end_line": 8,
        }
    )
    data["relationships"] = [
        {
            "relationship_id": "rel_1",
            "repo_id": "repo_1",
            "commit_sha": "commit_1",
            "source_symbol_id": "symbol_1",
            "target_symbol_id": "symbol_2",
            "relationship_type": "calls",
            "confidence": "ambiguous",
        }
    ]

    assert validate_records(
        data["chunks"], data["symbols"], data["relationships"]
    ) == []


def test_invalid_enums_are_reported():
    data = valid_data()
    data["symbols"][0]["symbol_type"] = "variable"
    data["relationships"] = [
        {
            "relationship_id": "rel_1",
            "repo_id": "repo_1",
            "commit_sha": "commit_1",
            "source_symbol_id": "symbol_1",
            "target_symbol_id": "symbol_1",
            "relationship_type": "extends",
            "confidence": "maybe",
        }
    ]

    errors = validate_records(data["chunks"], data["symbols"], data["relationships"])

    assert any("Symbol record 1" in error and "symbol_type" in error for error in errors)
    assert any("relationship_type" in error for error in errors)
    assert any("confidence" in error for error in errors)


def test_relationship_repo_and_commit_must_match_referenced_symbols():
    data = valid_data()
    data["relationships"] = [
        {
            "relationship_id": "rel_1",
            "repo_id": "repo_2",
            "commit_sha": "commit_2",
            "source_symbol_id": "symbol_1",
            "target_symbol_id": "symbol_1",
            "relationship_type": "references",
            "confidence": "resolved",
        }
    ]

    errors = validate_records(data["chunks"], data["symbols"], data["relationships"])

    assert any("repo_id" in error for error in errors)
    assert any("commit_sha" in error for error in errors)
