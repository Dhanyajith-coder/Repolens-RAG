"""Tests for schema-compatible symbol extraction."""

from dataclasses import asdict
import unittest

from analysis.symbol_extractor import SymbolRecord, extract_symbols
from ingestion.file_content_extractor import ExtractedFileContent
from ingestion.secret_scanner import scan_and_redact_secrets


_COMMIT_SHA = "a" * 40
_BLOB_SHA = "b" * 40
_REPO_ID = "repo-test"
_SYMBOL_FIELDS = (
    "symbol_id",
    "repo_id",
    "commit_sha",
    "blob_sha",
    "file_path",
    "symbol_name",
    "qualified_name",
    "symbol_type",
    "start_line",
    "end_line",
)
_SYMBOL_TYPES = {"function", "class", "method", "interface", "module"}


def _file(
    path: str,
    content: str,
    commit_sha: str = _COMMIT_SHA,
    blob_sha: str = _BLOB_SHA,
) -> ExtractedFileContent:
    return ExtractedFileContent(
        path=path,
        commit_sha=commit_sha,
        blob_sha=blob_sha,
        content=content,
        secret_findings=[],
    )


class TestSymbolExtractor(unittest.TestCase):
    def test_extracts_nested_python_symbols_with_normalized_qualified_names(self) -> None:
        source = (
            "class Service:\n"
            "    def run(self):\n"
            "        def nested():\n"
            "            return 1\n"
            "        return nested()\n"
            "def build():\n"
            "    return Service()"
        )

        symbols = extract_symbols(_file("src\\service.py", source), _REPO_ID)

        self.assertEqual(
            [(symbol.symbol_type, symbol.qualified_name) for symbol in symbols],
            [
                ("module", "src.service"),
                ("class", "src.service.Service"),
                ("method", "src.service.Service.run"),
                ("function", "src.service.Service.run.nested"),
                ("function", "src.service.build"),
            ],
        )
        self.assertTrue(all(symbol.file_path == "src\\service.py" for symbol in symbols))
        self.assertEqual((symbols[0].start_line, symbols[0].end_line), (1, 7))
        self.assertEqual(
            (symbols[3].start_line, symbols[3].end_line),
            (3, 4),
        )

    def test_extracts_java_and_typescript_interfaces_and_methods(self) -> None:
        java_symbols = extract_symbols(
            _file(
                "api/Reader.java",
                "public interface Reader {\n    String read();\n}\n",
            ),
            _REPO_ID,
        )
        typescript_symbols = extract_symbols(
            _file(
                "web\\api.ts",
                "export interface Api {\n    get(): string;\n}\n",
            ),
            _REPO_ID,
        )

        self.assertIn(
            ("interface", "api.Reader.Reader", "Reader"),
            [
                (symbol.symbol_type, symbol.qualified_name, symbol.symbol_name)
                for symbol in java_symbols
            ],
        )
        self.assertIn(
            ("method", "api.Reader.Reader.read", "read"),
            [
                (symbol.symbol_type, symbol.qualified_name, symbol.symbol_name)
                for symbol in java_symbols
            ],
        )
        self.assertIn(
            ("interface", "web.api.Api", "Api"),
            [
                (symbol.symbol_type, symbol.qualified_name, symbol.symbol_name)
                for symbol in typescript_symbols
            ],
        )
        self.assertIn(
            ("method", "web.api.Api.get", "get"),
            [
                (symbol.symbol_type, symbol.qualified_name, symbol.symbol_name)
                for symbol in typescript_symbols
            ],
        )

    def test_records_have_exact_schema_and_allowed_types(self) -> None:
        symbols = extract_symbols(
            _file("src/app.py", "def app():\n    return 1"),
            _REPO_ID,
        )

        self.assertTrue(symbols)
        self.assertTrue(all(isinstance(symbol, SymbolRecord) for symbol in symbols))
        for symbol in symbols:
            record = asdict(symbol)
            self.assertEqual(tuple(record), _SYMBOL_FIELDS)
            self.assertEqual(set(record), set(_SYMBOL_FIELDS))
            self.assertIn(symbol.symbol_type, _SYMBOL_TYPES)
            self.assertTrue(symbol.symbol_name.strip())
            self.assertTrue(symbol.qualified_name.strip())
            self.assertGreaterEqual(symbol.start_line, 1)
            self.assertGreaterEqual(symbol.end_line, symbol.start_line)

    def test_symbol_ids_are_stable_unique_and_commit_specific(self) -> None:
        source = "def first():\n    return 1\n\ndef second():\n    return 2"
        extracted = _file("functions.py", source)

        first_result = extract_symbols(extracted, _REPO_ID)
        second_result = extract_symbols(extracted, _REPO_ID)
        other_commit = extract_symbols(
            _file("functions.py", source, commit_sha="c" * 40),
            _REPO_ID,
        )

        ids = [symbol.symbol_id for symbol in first_result]
        self.assertEqual(ids, [symbol.symbol_id for symbol in second_result])
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(len(symbol_id) == 64 for symbol_id in ids))
        self.assertTrue(
            all(
                first.symbol_id != second.symbol_id
                for first, second in zip(first_result, other_commit)
            )
        )

    def test_unsupported_empty_and_syntax_error_files(self) -> None:
        unsupported = extract_symbols(
            _file("src/main.go", "package main"),
            _REPO_ID,
        )
        empty = extract_symbols(_file("empty.py", ""), _REPO_ID)
        syntax_error = extract_symbols(
            _file("broken.py", "def broken(:\n    pass"),
            _REPO_ID,
        )

        self.assertEqual(unsupported, [])
        self.assertEqual(empty, [])
        self.assertEqual(len(syntax_error), 1)
        self.assertEqual(syntax_error[0].symbol_type, "module")
        self.assertEqual(syntax_error[0].qualified_name, "broken")
        self.assertEqual((syntax_error[0].start_line, syntax_error[0].end_line), (1, 2))

    def test_symbol_records_contain_no_source_or_secret_content(self) -> None:
        secret = "metadata-must-not-leak-this-secret"
        scan_result = scan_and_redact_secrets(
            f'password = "{secret}"\n'
            "def authenticate():\n"
            "    return True"
        )

        symbols = extract_symbols(
            _file("auth.py", scan_result.sanitized_content),
            _REPO_ID,
        )

        self.assertNotIn(secret, repr(symbols))
        self.assertTrue(all(not hasattr(symbol, "content") for symbol in symbols))
        self.assertTrue(all(secret not in symbol.symbol_name for symbol in symbols))


if __name__ == "__main__":
    unittest.main()
