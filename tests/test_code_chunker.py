"""Tests for schema-compatible syntax-aware code chunking."""

from dataclasses import asdict
import unittest

from chunking.code_chunker import ChunkRecord, chunk_file
from ingestion.file_content_extractor import ExtractedFileContent
from ingestion.secret_scanner import scan_and_redact_secrets


_COMMIT_SHA = "a" * 40
_BLOB_SHA = "b" * 40
_REPO_ID = "repo-test"
_JSONL_FIELDS = (
    "chunk_id",
    "repo_id",
    "commit_sha",
    "blob_sha",
    "file_path",
    "symbol_name",
    "start_line",
    "end_line",
    "chunk_type",
    "content",
)


def _file(path: str, content: str) -> ExtractedFileContent:
    return ExtractedFileContent(
        path=path,
        commit_sha=_COMMIT_SHA,
        blob_sha=_BLOB_SHA,
        content=content,
        secret_findings=[],
    )


class TestCodeChunker(unittest.TestCase):
    def test_chunks_python_functions_methods_and_nested_functions(self) -> None:
        source = (
            "def outer():\n"
            "    def nested():\n"
            "        return 1\n"
            "    return nested()\n"
            "\n"
            "class Worker:\n"
            "    def run(self):\n"
            "        return 'done'"
        )

        chunks = chunk_file(_file("src/worker.py", source), _REPO_ID)

        self.assertEqual(
            [(chunk.chunk_type, chunk.symbol_name) for chunk in chunks],
            [
                ("code", "outer"),
                ("code", "Worker"),
                ("code", "run"),
            ],
        )
        self.assertTrue(chunks[0].content.startswith(source[: source.index("\n\n")]))
        self.assertIn("def nested():", chunks[0].content)
        self.assertIn("return 'done'", chunks[2].content)
        self.assertNotIn("def nested", [chunk.symbol_name for chunk in chunks])

    def test_preserves_class_attributes_without_overlapping_method_chunks(self) -> None:
        source = (
            "class Settings:\n"
            "    VERSION = 'v1'\n"
            "    ENABLED = True\n"
            "\n"
            "    def load(self):\n"
            "        return self.VERSION"
        )

        chunks = chunk_file(_file("settings.py", source), _REPO_ID)

        class_chunks = [
            chunk for chunk in chunks if chunk.symbol_name == "Settings"
        ]
        method_chunks = [chunk for chunk in chunks if "def load(self)" in chunk.content]
        self.assertEqual(len(class_chunks), 1)
        self.assertEqual(len(method_chunks), 1)
        self.assertEqual(class_chunks[0].chunk_type, "code")
        self.assertEqual(method_chunks[0].chunk_type, "code")
        self.assertIn("VERSION = 'v1'", class_chunks[0].content)
        self.assertIn("ENABLED = True", class_chunks[0].content)
        self.assertEqual(
            sum(chunk.content.count("VERSION = 'v1'") for chunk in chunks),
            1,
        )

    def test_groups_module_imports_separately_from_functions(self) -> None:
        source = (
            "import os\n"
            "from pathlib import Path\n"
            "\n"
            "def current_directory():\n"
            "    return Path(os.getcwd())"
        )

        chunks = chunk_file(_file("paths.py", source), _REPO_ID)

        imports = [
            chunk for chunk in chunks if "import os" in chunk.content
        ]
        functions = [chunk for chunk in chunks if chunk.symbol_name == "current_directory"]
        self.assertEqual(len(imports), 1)
        self.assertEqual(imports[0].chunk_type, "code")
        self.assertEqual(imports[0].symbol_name, "os, pathlib")
        self.assertEqual(
            imports[0].content,
            "import os\nfrom pathlib import Path\n\n",
        )
        self.assertEqual(
            [chunk.symbol_name for chunk in functions],
            ["current_directory"],
        )

    def test_uses_documentation_and_file_fallbacks(self) -> None:
        documentation = "# Overview\n\nA short paragraph.\n\n## Usage\nRun RepoLens."
        configuration = 'name = "repolens"\nactive = true'
        module_docstring = '"""Module documentation."""'

        documentation_chunks = chunk_file(
            _file("README.md", documentation),
            _REPO_ID,
            max_chunk_bytes=32,
        )
        docstring_chunks = chunk_file(
            _file("module.py", module_docstring),
            _REPO_ID,
        )
        configuration_chunks = chunk_file(
            _file("settings.toml", configuration),
            _REPO_ID,
        )
        requirements_chunks = chunk_file(
            _file("requirements.txt", "tree-sitter>=0.21"),
            _REPO_ID,
        )

        self.assertTrue(documentation_chunks)
        self.assertTrue(
            all(chunk.chunk_type == "doc" for chunk in documentation_chunks)
        )
        self.assertTrue(all(chunk.symbol_name is None for chunk in documentation_chunks))
        self.assertEqual(
            "".join(chunk.content for chunk in documentation_chunks),
            documentation,
        )
        self.assertEqual(docstring_chunks[0].chunk_type, "doc")
        self.assertIsNone(docstring_chunks[0].symbol_name)
        self.assertEqual(docstring_chunks[0].content, module_docstring)
        self.assertEqual(len(configuration_chunks), 1)
        self.assertEqual(configuration_chunks[0].chunk_type, "config")
        self.assertIsNone(configuration_chunks[0].symbol_name)
        self.assertEqual(configuration_chunks[0].content, configuration)
        self.assertEqual(requirements_chunks[0].chunk_type, "config")
        self.assertIsNone(requirements_chunks[0].symbol_name)

    def test_splits_oversized_functions_and_classes_within_byte_limit(self) -> None:
        function_source = "def process():\n" + "".join(
            f"    value_{index} = '{'x' * 24}'\n" for index in range(6)
        ) + "    return value_5"
        class_source = (
            "class Large:\n"
            f"    LABEL = '{'y' * 24}'\n"
            "    def first(self):\n"
            f"        return '{'a' * 26}'\n"
            "    def second(self):\n"
            f"        return '{'b' * 26}'"
        )
        max_chunk_bytes = 48

        function_chunks = chunk_file(
            _file("process.py", function_source),
            _REPO_ID,
            max_chunk_bytes=max_chunk_bytes,
        )
        class_chunks = chunk_file(
            _file("large.py", class_source),
            _REPO_ID,
            max_chunk_bytes=max_chunk_bytes,
        )

        for chunks in (function_chunks, class_chunks):
            self.assertTrue(chunks)
            self.assertTrue(
                all(
                    len(chunk.content.encode("utf-8")) <= max_chunk_bytes
                    for chunk in chunks
                )
            )
        self.assertEqual(
            "".join(chunk.content for chunk in function_chunks),
            function_source,
        )
        self.assertEqual(
            "".join(chunk.content for chunk in class_chunks),
            class_source,
        )
        self.assertTrue(any(chunk.symbol_name == "first" for chunk in class_chunks))
        self.assertTrue(any(chunk.symbol_name == "Large" for chunk in class_chunks))
        self.assertTrue(all(chunk.chunk_type == "code" for chunk in class_chunks))

    def test_preserves_unicode_bytes_and_one_based_line_numbers(self) -> None:
        source = "# café\n\ndef greet():\n    return 'olé'"

        chunks = chunk_file(_file("unicode.py", source), _REPO_ID)
        function = next(chunk for chunk in chunks if chunk.symbol_name == "greet")

        self.assertEqual((function.start_line, function.end_line), (3, 4))
        self.assertEqual(function.content, "def greet():\n    return 'olé'")
        self.assertEqual(
            function.content.encode("utf-8"),
            source.encode("utf-8")[
                source.encode("utf-8").index(b"def greet") :
            ],
        )
        self.assertEqual(chunks[0].chunk_type, "doc")
        self.assertIsNone(chunks[0].symbol_name)
        self.assertEqual(chunks[0].start_line, 1)

    def test_syntax_errors_and_unsupported_extensions_use_safe_fallbacks(self) -> None:
        invalid_source = "def broken(:\n    pass"
        unsupported_source = "an unsupported format"

        invalid_chunks = chunk_file(
            _file("broken.py", invalid_source),
            _REPO_ID,
        )
        source_fallback_chunks = chunk_file(
            _file("src/unsupported.go", "package sample\nfunc main() {}"),
            _REPO_ID,
        )
        unsupported_chunks = chunk_file(
            _file("notes.txt", unsupported_source),
            _REPO_ID,
        )

        self.assertEqual(len(invalid_chunks), 1)
        self.assertEqual(invalid_chunks[0].chunk_type, "code")
        self.assertEqual(invalid_chunks[0].symbol_name, "file:broken.py")
        self.assertEqual(invalid_chunks[0].content, invalid_source)
        self.assertEqual(len(source_fallback_chunks), 1)
        self.assertEqual(source_fallback_chunks[0].chunk_type, "code")
        self.assertEqual(source_fallback_chunks[0].symbol_name, "file:src/unsupported.go")
        self.assertEqual(len(unsupported_chunks), 1)
        self.assertEqual(unsupported_chunks[0].chunk_type, "doc")
        self.assertIsNone(unsupported_chunks[0].symbol_name)
        self.assertEqual(unsupported_chunks[0].content, unsupported_source)

    def test_records_follow_validator_chunk_type_and_symbol_rules(self) -> None:
        records = [
            *chunk_file(
                _file("src/app.py", "import os\n\ndef run():\n    return os.name"),
                _REPO_ID,
            ),
            *chunk_file(_file("README.md", "# Project docs"), _REPO_ID),
            *chunk_file(_file("settings.yaml", "active: true"), _REPO_ID),
        ]

        self.assertEqual(
            {record.chunk_type for record in records},
            {"code", "doc", "config"},
        )
        self.assertTrue(
            all(
                isinstance(record.symbol_name, str) and record.symbol_name.strip()
                for record in records
                if record.chunk_type == "code"
            )
        )
        self.assertTrue(
            all(
                record.symbol_name is None
                for record in records
                if record.chunk_type in {"doc", "config"}
            )
        )

    def test_chunk_ids_are_stable_and_distinct_for_different_chunks(self) -> None:
        source = "def first():\n    return 1\n\ndef second():\n    return 2"
        extracted = _file("functions.py", source)

        first_result = chunk_file(extracted, _REPO_ID)
        second_result = chunk_file(extracted, _REPO_ID)

        self.assertEqual(
            [chunk.chunk_id for chunk in first_result],
            [chunk.chunk_id for chunk in second_result],
        )
        self.assertEqual(len({chunk.chunk_id for chunk in first_result}), 2)

    def test_chunks_only_the_redacted_content_from_extracted_file(self) -> None:
        secret = "metadata-must-not-leak-this-secret"
        scan_result = scan_and_redact_secrets(
            f'password = "{secret}"\n'
        )
        extracted = _file("config.py", scan_result.sanitized_content)

        chunks = chunk_file(extracted, _REPO_ID)

        self.assertNotIn(secret, repr(chunks))
        self.assertNotIn(secret, "".join(chunk.content for chunk in chunks))
        self.assertIn("[REDACTED]", "".join(chunk.content for chunk in chunks))

    def test_empty_file_returns_no_chunks(self) -> None:
        chunks = chunk_file(_file("empty.py", ""), _REPO_ID)

        self.assertEqual(chunks, [])

    def test_records_match_the_exact_jsonl_schema(self) -> None:
        chunks = chunk_file(_file("app.py", "def app():\n    return 1"), _REPO_ID)

        self.assertTrue(chunks)
        self.assertTrue(all(isinstance(chunk, ChunkRecord) for chunk in chunks))
        self.assertEqual(tuple(asdict(chunks[0])), _JSONL_FIELDS)
        self.assertEqual(set(asdict(chunks[0])), set(_JSONL_FIELDS))


if __name__ == "__main__":
    unittest.main()
