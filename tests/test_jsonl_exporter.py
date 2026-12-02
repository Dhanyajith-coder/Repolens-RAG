"""Tests for deterministic, schema-compatible JSONL export."""

from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from analysis.relationship_extractor import RelationshipRecord
from analysis.symbol_extractor import SymbolRecord
from chunking.code_chunker import chunk_file
from ingestion.file_content_extractor import (
    ExcludedFileContent,
    ExtractedFileContent,
    FileContentExtractionResult,
)
from ingestion.secret_scanner import scan_and_redact_secrets
from storage.jsonl_exporter import (
    JsonlExportError,
    export_jsonl_files,
)

_REPO_ID = "repo-test"
_COMMIT_SHA = "a" * 40
_CHUNK_FIELDS = {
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
}
_SYMBOL_FIELDS = {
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
}
_RELATIONSHIP_FIELDS = {
    "relationship_id",
    "repo_id",
    "commit_sha",
    "source_symbol_id",
    "target_symbol_id",
    "relationship_type",
    "confidence",
}


def _file(
    path: str,
    content: str,
    *,
    commit_sha: str = _COMMIT_SHA,
    blob_sha: str = "b" * 40,
) -> ExtractedFileContent:
    scanned = scan_and_redact_secrets(content)
    return ExtractedFileContent(
        path=path,
        commit_sha=commit_sha,
        blob_sha=blob_sha,
        content=scanned.sanitized_content,
        secret_findings=scanned.findings,
    )


def _result(*files: ExtractedFileContent) -> FileContentExtractionResult:
    return FileContentExtractionResult(extracted=list(files), excluded=[])


class TestJsonlExporter(unittest.TestCase):
    def setUp(self) -> None:
        self._temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp_dir.cleanup)
        self.output_dir = Path(self._temp_dir.name) / "jsonl"

    def _export(
        self,
        extraction: FileContentExtractionResult | None = None,
        *,
        repo_id: str = _REPO_ID,
        commit_sha: str = _COMMIT_SHA,
    ):
        if extraction is None:
            extraction = _result(
                _file(
                    "src/app.py",
                    "import helpers\n"
                    "class Service:\n"
                    "    def run(self):\n"
                    "        return helpers.build()\n"
                    "\n"
                    "def build():\n"
                    "    return 'café 🚀'\n",
                )
            )
        return export_jsonl_files(
            extraction,
            repo_id,
            commit_sha,
            self.output_dir,
        )

    def _read_jsonl(self, path: Path) -> list[dict[str, object]]:
        return [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
        ]

    def test_writes_three_files_with_exact_schemas_and_json_types(self) -> None:
        paths = self._export()

        self.assertEqual(
            {path.name for path in (paths.chunks, paths.symbols, paths.relationships)},
            {"chunks.jsonl", "symbols.jsonl", "relationships.jsonl"},
        )
        chunks = self._read_jsonl(paths.chunks)
        symbols = self._read_jsonl(paths.symbols)
        relationships = self._read_jsonl(paths.relationships)
        self.assertTrue(chunks)
        self.assertTrue(symbols)

        for chunk in chunks:
            self.assertEqual(set(chunk), _CHUNK_FIELDS)
            self.assertIsInstance(chunk["chunk_id"], str)
            self.assertIsInstance(chunk["repo_id"], str)
            self.assertIsInstance(chunk["commit_sha"], str)
            self.assertIsInstance(chunk["blob_sha"], str)
            self.assertIsInstance(chunk["file_path"], str)
            self.assertIsInstance(chunk["content"], str)
            self.assertIsInstance(chunk["start_line"], int)
            self.assertNotIsInstance(chunk["start_line"], bool)
            self.assertIsInstance(chunk["end_line"], int)
            self.assertNotIsInstance(chunk["end_line"], bool)
            self.assertIn(chunk["chunk_type"], {"code", "doc", "config"})
            if chunk["chunk_type"] == "code":
                self.assertIsInstance(chunk["symbol_name"], str)
                self.assertTrue(chunk["symbol_name"].strip())
            else:
                self.assertIsNone(chunk["symbol_name"])

        for symbol in symbols:
            self.assertEqual(set(symbol), _SYMBOL_FIELDS)
            for field in (
                "symbol_id",
                "repo_id",
                "commit_sha",
                "blob_sha",
                "file_path",
                "symbol_name",
                "qualified_name",
            ):
                self.assertIsInstance(symbol[field], str)
            self.assertIn(
                symbol["symbol_type"],
                {"function", "class", "method", "interface", "module"},
            )
            self.assertIsInstance(symbol["start_line"], int)
            self.assertIsInstance(symbol["end_line"], int)

        symbol_ids = {symbol["symbol_id"] for symbol in symbols}
        for relationship in relationships:
            self.assertEqual(set(relationship), _RELATIONSHIP_FIELDS)
            self.assertIsInstance(relationship["relationship_id"], str)
            self.assertIsInstance(relationship["repo_id"], str)
            self.assertIsInstance(relationship["commit_sha"], str)
            self.assertIsInstance(relationship["source_symbol_id"], str)
            self.assertIn(relationship["source_symbol_id"], symbol_ids)
            self.assertIn(
                relationship["relationship_type"],
                {"imports", "calls", "inherits", "contains", "references"},
            )
            self.assertIn(
                relationship["confidence"],
                {"resolved", "ambiguous", "unresolved"},
            )
            if relationship["target_symbol_id"] is not None:
                self.assertIsInstance(relationship["target_symbol_id"], str)
                self.assertIn(relationship["target_symbol_id"], symbol_ids)

    def test_writes_utf8_one_object_per_line_and_deterministic_bytes(self) -> None:
        paths = self._export()
        first_bytes = {
            path.name: path.read_bytes()
            for path in (paths.chunks, paths.symbols, paths.relationships)
        }

        self._export()

        for path in (paths.chunks, paths.symbols, paths.relationships):
            content = path.read_bytes()
            self.assertEqual(content, first_bytes[path.name])
            self.assertNotIn(b"\r", content)
            if content:
                lines = content.splitlines()
                self.assertTrue(all(line for line in lines))
                self.assertTrue(all(isinstance(json.loads(line), dict) for line in lines))
        self.assertIn("café".encode("utf-8"), paths.chunks.read_bytes())
        self.assertIn("🚀".encode("utf-8"), paths.chunks.read_bytes())

    def test_empty_extraction_writes_three_empty_files(self) -> None:
        paths = self._export(_result())

        self.assertEqual(paths.chunks.read_bytes(), b"")
        self.assertEqual(paths.symbols.read_bytes(), b"")
        self.assertEqual(paths.relationships.read_bytes(), b"")

    def test_documentation_and_configuration_chunks_allow_null_symbols(self) -> None:
        paths = self._export(
            _result(
                _file("README.md", "Project overview\n\nUseful documentation.\n"),
                _file("settings.toml", "[tool]\nname = 'demo'\n", blob_sha="c" * 40),
            )
        )

        chunks = self._read_jsonl(paths.chunks)
        self.assertEqual({chunk["chunk_type"] for chunk in chunks}, {"doc", "config"})
        self.assertTrue(all(chunk["symbol_name"] is None for chunk in chunks))

    def test_identical_duplicate_ids_are_deduplicated(self) -> None:
        extracted = _file("src/app.py", "def run():\n    return 1\n")
        chunk = chunk_file(extracted, _REPO_ID)[0]
        extraction = _result(extracted)

        with patch("storage.jsonl_exporter.chunk_file", return_value=[chunk, chunk]):
            paths = export_jsonl_files(
                extraction,
                _REPO_ID,
                _COMMIT_SHA,
                self.output_dir,
            )

        self.assertEqual(len(self._read_jsonl(paths.chunks)), 1)

    def test_conflicting_duplicate_ids_fail_before_replacing_outputs(self) -> None:
        extracted = _file("src/app.py", "def run():\n    return 1\n")
        chunk = chunk_file(extracted, _REPO_ID)[0]
        conflict = replace(chunk, content=chunk.content + "# different\n")
        self.output_dir.mkdir()
        for name in ("chunks.jsonl", "symbols.jsonl", "relationships.jsonl"):
            (self.output_dir / name).write_text("previous\n", encoding="utf-8")

        with patch(
            "storage.jsonl_exporter.chunk_file",
            return_value=[chunk, conflict],
        ):
            with self.assertRaisesRegex(ValueError, "Conflicting records"):
                export_jsonl_files(
                    _result(extracted),
                    _REPO_ID,
                    _COMMIT_SHA,
                    self.output_dir,
                )

        self.assertTrue(
            all(
                (self.output_dir / name).read_text(encoding="utf-8") == "previous\n"
                for name in ("chunks.jsonl", "symbols.jsonl", "relationships.jsonl")
            )
        )

    def test_rejects_invalid_inputs_and_mismatched_commit(self) -> None:
        with self.assertRaises(TypeError):
            export_jsonl_files(object(), _REPO_ID, _COMMIT_SHA, self.output_dir)
        with self.assertRaises(ValueError):
            export_jsonl_files(_result(), " ", _COMMIT_SHA, self.output_dir)
        with self.assertRaises(ValueError):
            export_jsonl_files(_result(), _REPO_ID, " ", self.output_dir)
        with self.assertRaises(ValueError):
            export_jsonl_files(
                _result(_file("src/app.py", "print('x')", commit_sha="c" * 40)),
                _REPO_ID,
                _COMMIT_SHA,
                self.output_dir,
            )

    def test_rejects_generated_symbols_for_a_different_repository(self) -> None:
        extracted = _file("src/app.py", "def run():\n    return 1\n")
        foreign_symbol = replace(
            SymbolRecord(
                symbol_id="id",
                repo_id=_REPO_ID,
                commit_sha=_COMMIT_SHA,
                blob_sha=extracted.blob_sha,
                file_path=extracted.path,
                symbol_name="run",
                qualified_name="app.run",
                symbol_type="function",
                start_line=1,
                end_line=2,
            ),
            repo_id="another-repo",
        )
        with patch(
            "storage.jsonl_exporter.extract_symbols",
            return_value=[foreign_symbol],
        ):
            with self.assertRaises(ValueError):
                export_jsonl_files(
                    _result(extracted),
                    _REPO_ID,
                    _COMMIT_SHA,
                    self.output_dir,
                )
        self.assertFalse(self.output_dir.exists())

    def test_rejects_relationships_with_unknown_symbol_references(self) -> None:
        extracted = _file(
            "src/app.py",
            "def first():\n    return second()\n\ndef second():\n    return 2\n",
        )
        invalid_relationship = RelationshipRecord(
            relationship_id="relationship-id",
            repo_id=_REPO_ID,
            commit_sha=_COMMIT_SHA,
            source_symbol_id="missing-source",
            target_symbol_id=None,
            relationship_type="calls",
            confidence="unresolved",
        )
        with patch(
            "storage.jsonl_exporter.extract_relationships",
            return_value=[invalid_relationship],
        ):
            with self.assertRaisesRegex(ValueError, "source does not reference"):
                export_jsonl_files(
                    _result(extracted),
                    _REPO_ID,
                    _COMMIT_SHA,
                    self.output_dir,
                )
        self.assertFalse(self.output_dir.exists())

    def test_rejects_relationships_with_unknown_target_symbols(self) -> None:
        extracted = _file("src/app.py", "def run():\n    return 1\n")
        symbol = SymbolRecord(
            symbol_id="existing-symbol",
            repo_id=_REPO_ID,
            commit_sha=_COMMIT_SHA,
            blob_sha=extracted.blob_sha,
            file_path=extracted.path,
            symbol_name="run",
            qualified_name="app.run",
            symbol_type="function",
            start_line=1,
            end_line=2,
        )
        invalid_relationship = RelationshipRecord(
            relationship_id="relationship-id",
            repo_id=_REPO_ID,
            commit_sha=_COMMIT_SHA,
            source_symbol_id=symbol.symbol_id,
            target_symbol_id="missing-target",
            relationship_type="calls",
            confidence="resolved",
        )
        with (
            patch("storage.jsonl_exporter.extract_symbols", return_value=[symbol]),
            patch(
                "storage.jsonl_exporter.extract_relationships",
                return_value=[invalid_relationship],
            ),
        ):
            with self.assertRaisesRegex(ValueError, "targets must reference"):
                export_jsonl_files(
                    _result(extracted),
                    _REPO_ID,
                    _COMMIT_SHA,
                    self.output_dir,
                )
        self.assertFalse(self.output_dir.exists())

    def test_redacts_secret_values_and_omits_findings_and_exclusions(self) -> None:
        secret = "unexported-api-key-value"
        extracted = ExtractedFileContent(
            path="settings.py",
            commit_sha=_COMMIT_SHA,
            blob_sha="b" * 40,
            content=f'api_key = "{secret}"\n',
            secret_findings=[],
        )
        extraction = FileContentExtractionResult(
            extracted=[extracted],
            excluded=[
                ExcludedFileContent(
                    path="private.txt",
                    commit_sha=_COMMIT_SHA,
                    blob_sha="c" * 40,
                    reason="excluded metadata must not be exported",
                )
            ],
        )

        paths = self._export(extraction)
        exported = b"".join(
            path.read_bytes()
            for path in (paths.chunks, paths.symbols, paths.relationships)
        )

        self.assertNotIn(secret.encode("utf-8"), exported)
        self.assertNotIn(b"excluded metadata", exported)
        self.assertNotIn(b"secret_findings", exported)
        chunks = self._read_jsonl(paths.chunks)
        self.assertTrue(any("[REDACTED]" in chunk["content"] for chunk in chunks))

    def test_staging_write_failure_preserves_existing_outputs(self) -> None:
        self._export()
        original = {
            name: (self.output_dir / name).read_bytes()
            for name in ("chunks.jsonl", "symbols.jsonl", "relationships.jsonl")
        }
        from storage import jsonl_exporter

        original_write = jsonl_exporter._write_staged_file

        def fail_on_symbols(path: Path, content: str) -> None:
            if path.name == "symbols.jsonl":
                raise OSError("simulated staging failure")
            original_write(path, content)

        with patch(
            "storage.jsonl_exporter._write_staged_file",
            side_effect=fail_on_symbols,
        ):
            with self.assertRaises(OSError):
                self._export()

        self.assertEqual(
            {
                name: (self.output_dir / name).read_bytes()
                for name in original
            },
            original,
        )

    def test_replacement_failure_rolls_back_existing_and_new_targets(self) -> None:
        self.output_dir.mkdir()
        (self.output_dir / "chunks.jsonl").write_text("old chunks\n", encoding="utf-8")
        (self.output_dir / "relationships.jsonl").write_text(
            "old relationships\n",
            encoding="utf-8",
        )
        from storage import jsonl_exporter

        original_replace = jsonl_exporter.os.replace

        def fail_replacing_symbols(source: str | Path, destination: str | Path) -> None:
            source_path = Path(source)
            destination_path = Path(destination)
            if (
                source_path.parent.name == "staged"
                and destination_path.name == "symbols.jsonl"
            ):
                raise OSError("simulated replacement failure")
            original_replace(source, destination)

        with patch(
            "storage.jsonl_exporter.os.replace",
            side_effect=fail_replacing_symbols,
        ):
            with self.assertRaises(JsonlExportError):
                self._export()

        self.assertEqual(
            (self.output_dir / "chunks.jsonl").read_text(encoding="utf-8"),
            "old chunks\n",
        )
        self.assertFalse((self.output_dir / "symbols.jsonl").exists())
        self.assertEqual(
            (self.output_dir / "relationships.jsonl").read_text(encoding="utf-8"),
            "old relationships\n",
        )


if __name__ == "__main__":
    unittest.main()
