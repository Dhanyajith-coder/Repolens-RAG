"""Tests for reading Git tree metadata at a specific commit."""

from pathlib import Path
import tempfile
import unittest

from git import Actor, Repo

from ingestion.git_tree_reader import (
    CommitNotFoundError,
    GitTreeEntry,
    InvalidCommitSHAError,
    InvalidRepositoryPathError,
    read_git_tree,
)

_TEST_ACTOR = Actor("RepoLens Test", "test@example.com")


class TestGitTreeReader(unittest.TestCase):
    """Local Git repository tests for tree reading without checkout."""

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

    def test_reads_root_and_nested_files_from_requested_commit_without_checkout(
        self,
    ) -> None:
        (self.repo_path / "README.md").write_text("root file", encoding="utf-8")
        (self.repo_path / "src" / "nested").mkdir(parents=True)
        (self.repo_path / "src" / "main.py").write_text(
            "print('main')", encoding="utf-8"
        )
        (self.repo_path / "src" / "nested" / "module.py").write_text(
            "VALUE = 1", encoding="utf-8"
        )
        self.repo.index.add(["README.md", "src/main.py", "src/nested/module.py"])
        first_commit_sha = self._commit("initial files")

        (self.repo_path / "later.txt").write_text("later commit", encoding="utf-8")
        self.repo.index.add(["later.txt"])
        current_commit_sha = self._commit("add later file")

        entries = read_git_tree(self.repo, first_commit_sha)

        self.assertEqual(self.repo.head.commit.hexsha, current_commit_sha)
        self.assertTrue((self.repo_path / "later.txt").is_file())
        self.assertEqual(
            {entry.path for entry in entries},
            {"README.md", "src/main.py", "src/nested/module.py"},
        )
        self.assertTrue(all(isinstance(entry, GitTreeEntry) for entry in entries))

        root_entry = next(entry for entry in entries if entry.path == "README.md")
        self.assertEqual(root_entry.size, len(b"root file"))
        self.assertEqual(root_entry.mode, 0o100644)
        self.assertEqual(len(root_entry.blob_sha), 40)
        self.assertNotIn("later.txt", {entry.path for entry in entries})

    def test_accepts_repository_path_as_well_as_repo_object(self) -> None:
        file_path = self.repo_path / "root.txt"
        file_path.write_text("tree data", encoding="utf-8")
        self.repo.index.add(["root.txt"])
        commit_sha = self._commit("root file")

        entries = read_git_tree(self.repo_path, commit_sha)

        self.assertEqual([entry.path for entry in entries], ["root.txt"])

    def test_rejects_invalid_sha_and_invalid_repository_path(self) -> None:
        invalid_shas = ("abc1234", "g" * 40, "")
        for sha in invalid_shas:
            with self.subTest(sha=sha):
                with self.assertRaises(InvalidCommitSHAError):
                    read_git_tree(self.repo, sha)

        with self.assertRaises(InvalidRepositoryPathError):
            read_git_tree(Path(self._temp_dir.name) / "missing", "a" * 40)

        not_a_repo = Path(self._temp_dir.name) / "not-a-repository"
        not_a_repo.mkdir()
        with self.assertRaises(InvalidRepositoryPathError):
            read_git_tree(not_a_repo, "a" * 40)

    def test_missing_commit_raises_custom_error(self) -> None:
        with self.assertRaises(CommitNotFoundError):
            read_git_tree(self.repo, "0" * 40)

    def test_reads_empty_tree_commit(self) -> None:
        empty_commit_sha = self._commit("empty tree")

        self.assertEqual(read_git_tree(self.repo, empty_commit_sha), [])


if __name__ == "__main__":
    unittest.main()
