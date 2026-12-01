"""Tests for sanitized content extraction from exact Git commit blobs."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from git import Actor, Repo

from ingestion.file_content_extractor import (
    ExcludedFileContent,
    ExtractedFileContent,
    FileContentExtractionError,
    InvalidFilteredFilesError,
    extract_file_contents,
)
from ingestion.file_filter import (
    DEFAULT_MAX_FILE_SIZE_BYTES,
    FileFilterResult,
    filter_files,
)
from ingestion.git_tree_reader import (
    GitTreeEntry,
    InvalidCommitSHAError,
    read_git_tree,
)


_TEST_ACTOR = Actor("RepoLens Test", "test@example.com")


class TestFileContentExtractor(unittest.TestCase):
    """Local Git repository tests for blob extraction and sanitization."""

    def setUp(self) -> None:
        self._temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp_dir.cleanup)
        self.repo_path = Path(self._temp_dir.name) / "repository"
        self.repo = Repo.init(self.repo_path)
        self.addCleanup(self.repo.close)

    def _commit(self, message: str) -> str:
        commit = self.repo.index.commit(
            message,
            author=_TEST_ACTOR,
            committer=_TEST_ACTOR,
        )
        return commit.hexsha

    def _filter_for_commit(self, commit_sha: str) -> FileFilterResult:
        return filter_files(read_git_tree(self.repo, commit_sha))

    def test_extracts_exact_commit_blob_and_preserves_line_endings(self) -> None:
        original_content = b"first line\r\npassword=committed-secret\r\nlast line\r\n"
        file_path = self.repo_path / "src" / "app.py"
        file_path.parent.mkdir(parents=True)
        file_path.write_bytes(original_content)
        self.repo.index.add(["src/app.py"])
        commit_sha = self._commit("add source")

        file_path.write_bytes(b"working tree content\n")
        expected_blob_sha = next(
            entry.blob_sha
            for entry in read_git_tree(self.repo, commit_sha)
            if entry.path == "src/app.py"
        )
        result = extract_file_contents(
            self.repo,
            commit_sha,
            self._filter_for_commit(commit_sha),
        )

        self.assertEqual(len(result.extracted), 1)
        extracted = result.extracted[0]
        self.assertIsInstance(extracted, ExtractedFileContent)
        self.assertEqual(extracted.path, "src/app.py")
        self.assertEqual(extracted.commit_sha, commit_sha)
        self.assertEqual(extracted.blob_sha, expected_blob_sha)
        self.assertEqual(
            extracted.content,
            "first line\r\npassword=[REDACTED]\r\nlast line\r\n",
        )
        self.assertNotIn("committed-secret", extracted.content)
        self.assertNotIn("working tree content", extracted.content)
        self.assertEqual(extracted.secret_findings[0].line_number, 2)

    def test_rejects_file_not_in_actual_filter_output(self) -> None:
        file_path = self.repo_path / "assets" / "image.png"
        file_path.parent.mkdir(parents=True)
        file_path.write_bytes(b"not really an image")
        self.repo.index.add(["assets/image.png"])
        commit_sha = self._commit("add filtered file")
        entry = next(
            item
            for item in read_git_tree(self.repo, commit_sha)
            if item.path == "assets/image.png"
        )
        forged_result = FileFilterResult(included=[entry], excluded=[])

        with self.assertRaises(InvalidFilteredFilesError):
            extract_file_contents(self.repo, commit_sha, forged_result)

    def test_respects_custom_file_size_limit_during_commit_validation(self) -> None:
        custom_limit = DEFAULT_MAX_FILE_SIZE_BYTES + 32
        within_limit_path = self.repo_path / "within-limit.txt"
        over_limit_path = self.repo_path / "over-limit.txt"
        within_limit_path.write_bytes(b"a" * (DEFAULT_MAX_FILE_SIZE_BYTES + 1))
        over_limit_path.write_bytes(b"b" * (custom_limit + 1))
        self.repo.index.add(["within-limit.txt", "over-limit.txt"])
        commit_sha = self._commit("add files around custom size limit")
        filtered_files = filter_files(
            read_git_tree(self.repo, commit_sha),
            max_file_size_bytes=custom_limit,
        )

        self.assertEqual(filtered_files.max_file_size_bytes, custom_limit)
        result = extract_file_contents(self.repo, commit_sha, filtered_files)

        self.assertEqual(
            [item.path for item in result.extracted],
            ["within-limit.txt"],
        )
        self.assertEqual(
            [(item.path, item.reason) for item in result.excluded],
            [
                (
                    "over-limit.txt",
                    f"file size {custom_limit + 1} bytes exceeds limit "
                    f"of {custom_limit} bytes",
                )
            ],
        )

    def test_closes_only_repository_handles_it_opens(self) -> None:
        file_path = self.repo_path / "app.py"
        file_path.write_text("print('ok')\n", encoding="utf-8")
        self.repo.index.add(["app.py"])
        commit_sha = self._commit("add source")
        filtered_files = self._filter_for_commit(commit_sha)
        original_close = Repo.close

        with patch.object(
            Repo,
            "close",
            autospec=True,
            side_effect=original_close,
        ) as close_repo:
            extract_file_contents(self.repo_path, commit_sha, filtered_files)

        self.assertEqual(close_repo.call_count, 1)

        with patch.object(Repo, "close", autospec=True) as close_repo:
            extract_file_contents(self.repo, commit_sha, filtered_files)

        close_repo.assert_not_called()

    def test_rejects_entry_with_a_blob_sha_not_at_the_requested_commit(self) -> None:
        file_path = self.repo_path / "app.py"
        file_path.write_text("print('ok')\n", encoding="utf-8")
        self.repo.index.add(["app.py"])
        commit_sha = self._commit("add source")
        correct_entry = read_git_tree(self.repo, commit_sha)[0]
        incorrect_entry = GitTreeEntry(
            path=correct_entry.path,
            blob_sha="0" * 40,
            size=correct_entry.size,
            mode=correct_entry.mode,
        )

        with self.assertRaises(InvalidFilteredFilesError):
            extract_file_contents(
                self.repo,
                commit_sha,
                FileFilterResult(included=[incorrect_entry], excluded=[]),
            )

    def test_rejects_actual_blob_sha_mismatch_after_metadata_validation(self) -> None:
        file_path = self.repo_path / "app.py"
        file_path.write_text("print('ok')\n", encoding="utf-8")
        self.repo.index.add(["app.py"])
        commit_sha = self._commit("add source")
        actual_entry = read_git_tree(self.repo, commit_sha)[0]
        incorrect_blob_sha = (
            "0" * 40 if actual_entry.blob_sha != "0" * 40 else "1" * 40
        )
        inconsistent_entry = GitTreeEntry(
            path=actual_entry.path,
            blob_sha=incorrect_blob_sha,
            size=actual_entry.size,
            mode=actual_entry.mode,
        )
        filtered_files = filter_files([inconsistent_entry])

        with patch(
            "ingestion.file_content_extractor.read_git_tree",
            return_value=[inconsistent_entry],
        ):
            with self.assertRaises(FileContentExtractionError):
                extract_file_contents(self.repo, commit_sha, filtered_files)

    def test_excludes_binary_and_invalid_utf8_with_reasons(self) -> None:
        (self.repo_path / "unknown.bintext").write_bytes(b"plain\x00binary")
        (self.repo_path / "invalid.txt").write_bytes(b"invalid \xff utf-8")
        self.repo.index.add(["unknown.bintext", "invalid.txt"])
        commit_sha = self._commit("add undecodable files")

        result = extract_file_contents(
            self.repo,
            commit_sha,
            self._filter_for_commit(commit_sha),
        )

        self.assertEqual(result.extracted, [])
        self.assertTrue(
            all(
                isinstance(item, ExcludedFileContent)
                for item in result.excluded
            )
        )
        self.assertEqual(
            {item.path: item.reason for item in result.excluded},
            {
                "unknown.bintext": "binary content (NUL byte detected)",
                "invalid.txt": "content is not valid UTF-8",
            },
        )

    def test_secret_values_do_not_appear_in_returned_objects(self) -> None:
        secret = "metadata-must-not-leak-this-secret"
        file_path = self.repo_path / "config.py"
        file_path.write_text(f'api_key = "{secret}"\n', encoding="utf-8")
        self.repo.index.add(["config.py"])
        commit_sha = self._commit("add config")

        result = extract_file_contents(
            self.repo,
            commit_sha,
            self._filter_for_commit(commit_sha),
        )

        self.assertNotIn(secret, repr(result))
        self.assertNotIn(secret, result.extracted[0].content)
        self.assertEqual(result.extracted[0].secret_findings[0].secret_type, "api_key")

    def test_rejects_invalid_commit_sha(self) -> None:
        with self.assertRaises(InvalidCommitSHAError):
            extract_file_contents(
                self.repo,
                "not-a-commit-sha",
                FileFilterResult(included=[], excluded=[]),
            )


if __name__ == "__main__":
    unittest.main()
