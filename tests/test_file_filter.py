"""Tests for filtering Git tree entries using metadata."""

import unittest

from ingestion.file_filter import (
    DEFAULT_MAX_FILE_SIZE_BYTES,
    filter_files,
)
from ingestion.git_tree_reader import GitTreeEntry


def _entry(
    path: str,
    size: int = 100,
    mode: int = 0o100644,
) -> GitTreeEntry:
    return GitTreeEntry(path=path, blob_sha="a" * 40, size=size, mode=mode)


class TestFileFilter(unittest.TestCase):
    def test_retains_source_documentation_and_configuration_files(self) -> None:
        entries = [
            _entry("src/main.py"),
            _entry("src/App.tsx"),
            _entry("README.md"),
            _entry("pyproject.toml"),
            _entry(".github/workflows/ci.yml"),
        ]

        result = filter_files(entries)

        self.assertEqual(result.included, entries)
        self.assertEqual(result.excluded, [])

    def test_excludes_dependency_vendor_build_and_cache_directories(self) -> None:
        paths = (
            "node_modules/pkg/index.js",
            "vendor/library/source.go",
            ".venv/lib/python/site.py",
            "venv/lib/python/site.py",
            "src/__pycache__/module.pyc",
            ".git/objects/pack",
            "build/output.js",
            "dist/app.js",
            "target/classes/App.class",
            "out/generated.js",
            ".cache/tool/data.json",
            ".pytest_cache/v/cache/nodeids",
            ".mypy_cache/3.11/module.json",
            ".ruff_cache/content/file",
            ".tox/py311/lib/site.py",
            ".nox/session/lib/site.py",
            ".next/server/app.js",
            ".nuxt/dist/app.js",
            ".parcel-cache/data",
            ".turbo/cache",
            "coverage/report.json",
            "htmlcov/index.html",
            ".nyc_output/coverage.json",
        )

        result = filter_files([_entry(path) for path in paths])

        self.assertEqual(result.included, [])
        self.assertEqual(len(result.excluded), len(paths))
        self.assertTrue(
            all(
                item.reason.startswith("inside excluded directory")
                for item in result.excluded
            )
        )

    def test_excludes_generated_minified_and_source_map_files(self) -> None:
        paths = (
            "web/app.min.js",
            "web/site.min.css",
            "web/app.js.map",
            "src/model.generated.ts",
            "src/Form.Designer.cs",
            "src/generated_client.py",
            "src/service_pb2.py",
            "web/app.bundle.js",
        )

        result = filter_files([_entry(path) for path in paths])

        self.assertEqual(result.included, [])
        self.assertTrue(
            all(item.reason == "generated file" for item in result.excluded)
        )

    def test_excludes_known_binary_extensions(self) -> None:
        paths = (
            "assets/logo.png",
            "archives/source.zip",
            "bin/tool.exe",
            "audio/theme.mp3",
            "video/demo.mp4",
        )

        result = filter_files([_entry(path) for path in paths])

        self.assertEqual(result.included, [])
        self.assertTrue(
            all(
                item.reason.startswith("binary file extension")
                for item in result.excluded
            )
        )

    def test_excludes_files_larger_than_configured_limit(self) -> None:
        result = filter_files([_entry("large.txt", size=11)], max_file_size_bytes=10)

        self.assertEqual(result.included, [])
        self.assertEqual(len(result.excluded), 1)
        self.assertIn("11 bytes", result.excluded[0].reason)

    def test_retains_file_exactly_at_configured_limit(self) -> None:
        entry = _entry("exact.txt", size=10)

        result = filter_files([entry], max_file_size_bytes=10)

        self.assertEqual(result.included, [entry])
        self.assertEqual(result.excluded, [])
        self.assertEqual(DEFAULT_MAX_FILE_SIZE_BYTES, 1024 * 1024)

    def test_path_rules_are_case_insensitive(self) -> None:
        paths = (
            "SRC/NODE_MODULES/pkg.js",
            "WEB/APP.MIN.JS",
            "ASSETS/IMAGE.PNG",
            "Coverage/Report.json",
        )

        result = filter_files([_entry(path) for path in paths])

        self.assertEqual(result.included, [])
        self.assertEqual(len(result.excluded), len(paths))

    def test_keeps_useful_github_directory(self) -> None:
        entry = _entry(".github/workflows/ci.yml")

        result = filter_files([entry])

        self.assertEqual(result.included, [entry])

    def test_excludes_symbolic_links_but_retains_executable_files(self) -> None:
        symbolic_link = _entry("src/link.py", mode=0o120000)
        executable = _entry("bin/tool", mode=0o100755)

        result = filter_files([symbolic_link, executable])

        self.assertEqual(result.included, [executable])
        self.assertEqual(len(result.excluded), 1)
        self.assertIs(result.excluded[0].entry, symbolic_link)
        self.assertEqual(result.excluded[0].reason, "symbolic link")

    def test_empty_input_returns_empty_result(self) -> None:
        result = filter_files([])

        self.assertEqual(result.included, [])
        self.assertEqual(result.excluded, [])

    def test_does_not_modify_original_entries(self) -> None:
        included = _entry("src/app.py")
        excluded = _entry("node_modules/pkg/index.js")
        original_values = (
            (included.path, included.blob_sha, included.size, included.mode),
            (excluded.path, excluded.blob_sha, excluded.size, excluded.mode),
        )

        result = filter_files([included, excluded])

        self.assertIs(result.included[0], included)
        self.assertIs(result.excluded[0].entry, excluded)
        self.assertEqual(
            (
                (included.path, included.blob_sha, included.size, included.mode),
                (excluded.path, excluded.blob_sha, excluded.size, excluded.mode),
            ),
            original_values,
        )

    def test_rejects_invalid_size_limit(self) -> None:
        for invalid_limit in (-1, 1.5, True):
            with self.subTest(invalid_limit=invalid_limit):
                with self.assertRaises(ValueError):
                    filter_files([], max_file_size_bytes=invalid_limit)


if __name__ == "__main__":
    unittest.main()
