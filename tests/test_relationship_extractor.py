"""Tests for schema-compatible repository relationship extraction."""

from dataclasses import asdict, replace
import unittest

from analysis.relationship_extractor import (
    RelationshipRecord,
    extract_relationships,
)
from analysis.symbol_extractor import SymbolRecord, extract_symbols
from ingestion.file_content_extractor import ExtractedFileContent


_COMMIT_SHA = "a" * 40
_REPO_ID = "repo-test"
_RELATIONSHIP_FIELDS = (
    "relationship_id",
    "repo_id",
    "commit_sha",
    "source_symbol_id",
    "target_symbol_id",
    "relationship_type",
    "confidence",
)
_RELATIONSHIP_TYPES = {
    "imports",
    "calls",
    "inherits",
    "contains",
    "references",
}
_CONFIDENCE_VALUES = {"resolved", "ambiguous", "unresolved"}


def _file(path: str, content: str, *, commit_sha: str = _COMMIT_SHA) -> ExtractedFileContent:
    return ExtractedFileContent(
        path=path,
        commit_sha=commit_sha,
        blob_sha=(hex(sum(path.encode("utf-8")) % 16)[2:] * 40),
        content=content,
        secret_findings=[],
    )


def _symbols(files: list[ExtractedFileContent]) -> list[SymbolRecord]:
    return [
        symbol
        for extracted_file in files
        for symbol in extract_symbols(extracted_file, _REPO_ID)
    ]


def _relationships(
    files: list[ExtractedFileContent],
    symbols: list[SymbolRecord] | None = None,
) -> list[RelationshipRecord]:
    return extract_relationships(
        files,
        _symbols(files) if symbols is None else symbols,
        _REPO_ID,
        _COMMIT_SHA,
    )


class TestRelationshipExtractor(unittest.TestCase):
    def test_extracts_all_relationship_types_and_cross_file_targets(self) -> None:
        files = [
            _file(
                "base.py",
                "class Base:\n"
                "    pass\n"
                "\n"
                "def helper():\n"
                "    return 1\n",
            ),
            _file(
                "child.py",
                "from base import Base as Parent\n"
                "from base import helper as imported_helper\n"
                "\n"
                "class Child(Parent):\n"
                "    def run(self):\n"
                "        imported_helper()\n"
                "        self.finish()\n"
                "        return helper\n"
                "\n"
                "    def finish(self):\n"
                "        return 2\n",
            ),
        ]
        symbols = _symbols(files)

        relationships = _relationships(files, symbols)
        relationship_types = {item.relationship_type for item in relationships}

        self.assertEqual(
            relationship_types,
            {"imports", "calls", "inherits", "contains", "references"},
        )
        base_helper = next(
            symbol for symbol in symbols if symbol.qualified_name == "base.helper"
        )
        child_module = next(
            symbol for symbol in symbols if symbol.qualified_name == "child"
        )
        imported_helper_edges = [
            item
            for item in relationships
            if item.relationship_type == "imports"
            and item.source_symbol_id == child_module.symbol_id
            and item.target_symbol_id == base_helper.symbol_id
        ]
        child_class = next(
            symbol for symbol in symbols if symbol.symbol_name == "Child"
        )
        child_methods = {
            symbol.symbol_id
            for symbol in symbols
            if symbol.symbol_type == "method"
            and symbol.qualified_name.startswith(child_class.qualified_name + ".")
        }
        containment_edges = [
            item
            for item in relationships
            if item.relationship_type == "contains"
            and item.source_symbol_id == child_class.symbol_id
        ]
        cross_file_call = [
            item
            for item in relationships
            if item.relationship_type == "calls"
            and item.target_symbol_id == base_helper.symbol_id
        ]
        self.assertEqual(len(imported_helper_edges), 1)
        self.assertEqual(
            {item.target_symbol_id for item in containment_edges},
            child_methods,
        )
        self.assertEqual(len(cross_file_call), 1)
        self.assertEqual(cross_file_call[0].confidence, "resolved")

    def test_resolves_nested_scope_calls_to_the_nested_symbol(self) -> None:
        files = [
            _file(
                "nested.py",
                "def helper():\n"
                "    return 1\n"
                "\n"
                "def outer():\n"
                "    def inner():\n"
                "        helper()\n"
                "    inner()\n",
            )
        ]
        symbols = _symbols(files)
        relationships = _relationships(files, symbols)
        inner = next(symbol for symbol in symbols if symbol.symbol_name == "inner")
        calls_from_inner = [
            item
            for item in relationships
            if item.relationship_type == "calls"
            and item.source_symbol_id == inner.symbol_id
        ]

        self.assertEqual(len(calls_from_inner), 1)
        helper = next(symbol for symbol in symbols if symbol.symbol_name == "helper")
        self.assertEqual(calls_from_inner[0].target_symbol_id, helper.symbol_id)

    def test_emits_unresolved_edges_with_null_targets_without_inventing_targets(self) -> None:
        files = [
            _file(
                "consumer.py",
                "from external_package import dependency\n"
                "\n"
                "def dependency():\n"
                "    return None\n"
                "\n"
                "def run():\n"
                "    missing_function()\n",
            )
        ]

        relationships = _relationships(files)
        unresolved = [
            item for item in relationships if item.confidence == "unresolved"
        ]

        self.assertEqual(len(unresolved), 2)
        self.assertEqual(
            {item.relationship_type for item in unresolved},
            {"imports", "calls"},
        )
        self.assertTrue(all(item.target_symbol_id is None for item in unresolved))

    def test_emits_one_ambiguous_relationship_per_plausible_candidate(self) -> None:
        files = [
            _file("alpha.py", "def shared():\n    return 'a'\n"),
            _file("beta.py", "def shared():\n    return 'b'\n"),
            _file("caller.py", "def run():\n    shared()\n"),
        ]
        symbols = _symbols(files)

        relationships = _relationships(files, symbols)
        ambiguous = [
            item
            for item in relationships
            if item.relationship_type == "calls"
            and item.confidence == "ambiguous"
        ]
        expected_targets = {
            symbol.symbol_id
            for symbol in symbols
            if symbol.symbol_name == "shared"
        }

        self.assertEqual(
            {item.target_symbol_id for item in ambiguous},
            expected_targets,
        )

    def test_deduplicates_repeated_edges_and_generates_stable_ids(self) -> None:
        files = [
            _file("target.py", "def helper():\n    return 1\n"),
            _file(
                "caller.py",
                "def run():\n"
                "    helper()\n"
                "    helper()\n",
            ),
        ]
        symbols = _symbols(files)

        first = _relationships(files, symbols)
        second = _relationships(files, symbols)
        calls = [item for item in first if item.relationship_type == "calls"]

        self.assertEqual(
            [item.relationship_id for item in first],
            [item.relationship_id for item in second],
        )
        self.assertEqual(len(calls), 1)
        self.assertEqual(
            len({item.relationship_id for item in first}),
            len(first),
        )

    def test_validates_exact_schema_types_and_metadata_only_records(self) -> None:
        secret = "metadata-only-secret-value"
        files = [
            _file(
                "secure.py",
                f"def helper():\n    return 1\npassword = '{secret}'\n"
                "def run():\n    return helper\n",
            )
        ]

        relationships = _relationships(files)

        self.assertTrue(relationships)
        for relationship in relationships:
            self.assertIsInstance(relationship, RelationshipRecord)
            record = asdict(relationship)
            self.assertEqual(tuple(record), _RELATIONSHIP_FIELDS)
            self.assertEqual(set(record), set(_RELATIONSHIP_FIELDS))
            self.assertIn(relationship.relationship_type, _RELATIONSHIP_TYPES)
            self.assertIn(relationship.confidence, _CONFIDENCE_VALUES)
            self.assertEqual(len(relationship.relationship_id), 64)
        self.assertNotIn(secret, repr(relationships))
        self.assertTrue(
            all(not hasattr(relationship, "content") for relationship in relationships)
        )

    def test_rejects_mismatched_repository_and_commit_inputs(self) -> None:
        files = [_file("module.py", "def work():\n    return 1\n")]
        symbols = _symbols(files)
        wrong_repository = [replace(symbols[0], repo_id="other-repo")]
        wrong_commit = [replace(symbols[0], commit_sha="c" * 40)]
        wrong_blob = [replace(symbols[0], blob_sha="f" * 40)]

        with self.assertRaisesRegex(ValueError, "requested repository"):
            _relationships(files, wrong_repository)
        with self.assertRaisesRegex(ValueError, "requested commit"):
            _relationships(files, wrong_commit)
        with self.assertRaisesRegex(ValueError, "Blob SHA mismatch"):
            _relationships(files, wrong_blob)
        with self.assertRaisesRegex(ValueError, "repo_id"):
            extract_relationships(files, symbols, "", _COMMIT_SHA)
        with self.assertRaisesRegex(ValueError, "requested commit"):
            extract_relationships(
                [
                    _file(
                        "module.py",
                        "def work():\n    return 1\n",
                        commit_sha="c" * 40,
                    )
                ],
                symbols,
                _REPO_ID,
                _COMMIT_SHA,
            )

    def test_local_parameter_shadowing_does_not_resolve_to_unrelated_symbol(self) -> None:
        files = [
            _file("target.py", "def helper():\n    return 1\n"),
            _file(
                "caller.py",
                "def run(helper):\n"
                "    helper()\n",
            ),
        ]

        relationships = _relationships(files)
        helper = next(symbol for symbol in _symbols(files) if symbol.symbol_name == "helper")
        call_edges = [item for item in relationships if item.relationship_type == "calls"]

        self.assertEqual(len(call_edges), 1)
        self.assertEqual(call_edges[0].confidence, "unresolved")
        self.assertIsNone(call_edges[0].target_symbol_id)
        self.assertNotEqual(call_edges[0].target_symbol_id, helper.symbol_id)

    def test_ordinary_local_variables_do_not_create_reference_edges(self) -> None:
        files = [
            _file("target.py", "def helper():\n    return 1\n"),
            _file(
                "caller.py",
                "def run():\n"
                "    helper = 2\n"
                "    return helper\n",
            ),
        ]

        relationships = _relationships(files)
        run = next(symbol for symbol in _symbols(files) if symbol.symbol_name == "run")
        references = [
            item
            for item in relationships
            if item.relationship_type == "references"
            and item.source_symbol_id == run.symbol_id
        ]

        self.assertEqual(references, [])

    def test_extracts_java_and_typescript_inheritance_and_calls(self) -> None:
        java_files = [
            _file(
                "java/Types.java",
                "interface Contract { void run(); }\n"
                "class Base { void helper() {} }\n"
                "class Child extends Base implements Contract {\n"
                "    public void run() { helper(); }\n"
                "}\n",
            )
        ]
        typescript_files = [
            _file(
                "web/types.ts",
                "interface Contract { run(): void; }\n"
                "class Child implements Contract {\n"
                "    run() { helper(); }\n"
                "}\n"
                "function helper() {}\n",
            )
        ]

        java_relationships = _relationships(java_files)
        typescript_relationships = _relationships(typescript_files)

        self.assertTrue(
            any(item.relationship_type == "inherits" for item in java_relationships)
        )
        self.assertTrue(
            any(item.relationship_type == "calls" for item in java_relationships)
        )
        self.assertTrue(
            any(item.relationship_type == "inherits" for item in typescript_relationships)
        )
        self.assertTrue(
            any(item.relationship_type == "calls" for item in typescript_relationships)
        )

    def test_rejects_invalid_input_types(self) -> None:
        with self.assertRaises(TypeError):
            extract_relationships(
                "not-a-file-sequence", [], _REPO_ID, _COMMIT_SHA
            )  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            extract_relationships(
                [], ["not-a-symbol"], _REPO_ID, _COMMIT_SHA
            )  # type: ignore[list-item]


if __name__ == "__main__":
    unittest.main()
