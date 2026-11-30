"""Tests for commit-to-file blob mapping persistence."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ingestion.git_tree_reader import GitTreeEntry
from storage import database
from storage.commit_file_repository import (
    FileMappingConflictError,
    get_commit_file_mappings,
    store_commit_file_mappings,
)


_REPOSITORY = "https://github.com/octocat/Hello-World"


def _entry(path: str, blob_sha: str) -> GitTreeEntry:
    return GitTreeEntry(path=path, blob_sha=blob_sha, size=1, mode=0o100644)


class TestCommitFileRepository(unittest.TestCase):
    def setUp(self) -> None:
        self._temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._temp_dir.name) / "test_repolens.db"
        self._db_patch = patch.object(database, "DB_PATH", self.db_path)
        self._db_patch.start()

    def tearDown(self) -> None:
        self._db_patch.stop()
        self._temp_dir.cleanup()

    def test_stores_multiple_file_paths_and_blob_shas(self) -> None:
        commit_sha = "a" * 40
        entries = [
            _entry("README.md", "1" * 40),
            _entry("src/main.py", "2" * 40),
        ]

        inserted = store_commit_file_mappings(_REPOSITORY, commit_sha, entries)

        self.assertEqual(inserted, 2)
        self.assertEqual(
            get_commit_file_mappings(_REPOSITORY, commit_sha),
            [
                {
                    "repository": _REPOSITORY,
                    "commit_sha": commit_sha,
                    "file_path": "README.md",
                    "blob_sha": "1" * 40,
                },
                {
                    "repository": _REPOSITORY,
                    "commit_sha": commit_sha,
                    "file_path": "src/main.py",
                    "blob_sha": "2" * 40,
                },
            ],
        )

    def test_supports_multiple_commits_and_reuses_unchanged_blob_sha(self) -> None:
        first_commit = "a" * 40
        second_commit = "b" * 40
        unchanged_blob = "c" * 40

        store_commit_file_mappings(
            _REPOSITORY,
            first_commit,
            [_entry("README.md", unchanged_blob), _entry("old.py", "d" * 40)],
        )
        store_commit_file_mappings(
            _REPOSITORY,
            second_commit,
            [_entry("README.md", unchanged_blob), _entry("new.py", "e" * 40)],
        )

        first_mappings = get_commit_file_mappings(_REPOSITORY, first_commit)
        second_mappings = get_commit_file_mappings(_REPOSITORY, second_commit)
        self.assertEqual(len(first_mappings), 2)
        self.assertEqual(len(second_mappings), 2)
        self.assertEqual(first_mappings[0]["blob_sha"], unchanged_blob)
        self.assertEqual(second_mappings[0]["blob_sha"], unchanged_blob)

    def test_duplicate_entries_and_repeated_calls_do_not_duplicate_mappings(self) -> None:
        commit_sha = "a" * 40
        entry = _entry("README.md", "b" * 40)

        inserted = store_commit_file_mappings(
            _REPOSITORY,
            commit_sha,
            [entry, entry],
        )
        repeated_inserted = store_commit_file_mappings(
            _REPOSITORY,
            commit_sha,
            [entry],
        )

        self.assertEqual(inserted, 1)
        self.assertEqual(repeated_inserted, 0)
        self.assertEqual(len(get_commit_file_mappings(_REPOSITORY, commit_sha)), 1)

    def test_rejects_conflicting_blob_shas_for_one_commit_path(self) -> None:
        with self.assertRaises(FileMappingConflictError):
            store_commit_file_mappings(
                _REPOSITORY,
                "a" * 40,
                [_entry("README.md", "b" * 40), _entry("README.md", "c" * 40)],
            )

        self.assertEqual(get_commit_file_mappings(_REPOSITORY, "a" * 40), [])

    def test_rejects_invalid_repository_commit_sha_and_entries(self) -> None:
        valid_sha = "a" * 40
        valid_entry = _entry("README.md", "b" * 40)

        invalid_calls = (
            ("", valid_sha, [valid_entry]),
            (_REPOSITORY, "short-sha", [valid_entry]),
            (_REPOSITORY, valid_sha, ["not a GitTreeEntry"]),
            (_REPOSITORY, valid_sha, [_entry("", "b" * 40)]),
            (_REPOSITORY, valid_sha, [_entry("README.md", "not-a-blob-sha")]),
        )
        for repository, commit_sha, entries in invalid_calls:
            with self.subTest(repository=repository, commit_sha=commit_sha):
                with self.assertRaises(ValueError):
                    store_commit_file_mappings(repository, commit_sha, entries)

    def test_empty_entries_and_missing_commit_lookup_return_empty_results(self) -> None:
        commit_sha = "a" * 40

        self.assertEqual(store_commit_file_mappings(_REPOSITORY, commit_sha, []), 0)
        self.assertEqual(get_commit_file_mappings(_REPOSITORY, commit_sha), [])


if __name__ == "__main__":
    unittest.main()
