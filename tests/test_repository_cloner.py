"""Offline unit tests for secure temporary GitHub repository cloning."""

from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from git import Repo
from git.exc import GitCommandError

from ingestion.github_preflight import (
    GitHubNetworkError,
    GitHubRepoPreflightResult,
    RateLimitInfo,
    RepositoryNotFoundOrPrivateError,
)
from ingestion.repository_cloner import (
    InvalidRepositoryError,
    RepositoryCloneFailureError,
    RepositoryCloneNetworkError,
    RepositoryCloneTimeoutError,
    RepositoryTooLargeError,
    clone_repository,
)
from ingestion.url_validator import ValidatedGitHubRepo, validate_github_url


def _make_repo() -> ValidatedGitHubRepo:
    return validate_github_url("https://github.com/octocat/Hello-World")


def _make_preflight_result(size_kb: int = 1024) -> GitHubRepoPreflightResult:
    repo = _make_repo()
    return GitHubRepoPreflightResult(
        repo=repo,
        api_url="https://api.github.com/repos/octocat/Hello-World",
        exists=True,
        is_public=True,
        visibility="public",
        size_kb=size_kb,
        rate_limit=RateLimitInfo(),
    )


class TestRepositoryCloner(unittest.TestCase):
    """Repository clone policy, cleanup, and failure mapping tests."""

    @patch("ingestion.repository_cloner.Repo.clone_from")
    @patch("ingestion.repository_cloner.check_github_repository")
    def test_clones_with_secure_options_and_cleans_up(
        self,
        preflight: Mock,
        clone_from: Mock,
    ) -> None:
        validated_repo = _make_repo()
        preflight.return_value = _make_preflight_result()
        cloned_repo = Mock(spec=Repo)

        def fake_clone(url: str, to_path: str, **kwargs: object) -> Repo:
            Path(to_path).mkdir()
            return cloned_repo

        clone_from.side_effect = fake_clone

        with clone_repository(validated_repo, timeout=30) as result:
            self.assertIs(result, cloned_repo)
            clone_args, clone_kwargs = clone_from.call_args
            clone_path = Path(clone_args[1])
            self.assertEqual(clone_args[0], validated_repo.canonical_url)
            self.assertTrue(clone_path.is_dir())
            self.assertTrue(clone_path.parent.name.startswith("repolens-clone-"))
            self.assertIn("--no-recurse-submodules", clone_kwargs["multi_options"])
            self.assertIn("--depth=1", clone_kwargs["multi_options"])

            environment = clone_kwargs["env"]
            self.assertEqual(environment["GIT_ALLOW_PROTOCOL"], "https")
            self.assertEqual(environment["GIT_CONFIG_NOSYSTEM"], "1")
            self.assertEqual(environment["GIT_CONFIG_COUNT"], "6")
            self.assertEqual(environment["GIT_CONFIG_VALUE_3"], "30")
            self.assertEqual(environment["GIT_CONFIG_VALUE_4"], "1024")
            self.assertEqual(environment["GIT_CONFIG_VALUE_5"], "30")
            self.assertEqual(environment["GIT_CONFIG_VALUE_0"], str(clone_path.parent / "empty-hooks"))
            self.assertEqual(environment["GIT_TEMPLATE_DIR"], str(clone_path.parent / "empty-template"))
            self.assertTrue((clone_path.parent / "empty.gitconfig").is_file())

        self.assertFalse(clone_path.parent.exists())
        cloned_repo.close.assert_called_once()
        preflight.assert_called_once()
        clone_from.assert_called_once()

    @patch("ingestion.repository_cloner.Repo.clone_from")
    @patch("ingestion.repository_cloner.check_github_repository")
    def test_disables_http_redirects_in_clone_configuration(
        self,
        preflight: Mock,
        clone_from: Mock,
    ) -> None:
        preflight.return_value = _make_preflight_result()
        clone_from.return_value = Mock(spec=Repo)

        with clone_repository(_make_repo()):
            environment = clone_from.call_args.kwargs["env"]
            self.assertEqual(environment["GIT_CONFIG_KEY_2"], "http.followRedirects")
            self.assertEqual(environment["GIT_CONFIG_VALUE_2"], "false")
            self.assertNotIn("GIT_CONFIG_PARAMETERS", environment)
            self.assertEqual(environment["GIT_ALLOW_PROTOCOL"], "https")

    @patch("ingestion.repository_cloner.check_github_repository")
    def test_rejects_unvalidated_and_spoofed_repository_objects(
        self,
        preflight: Mock,
    ) -> None:
        invalid_repositories: list[object] = [
            "https://github.com/octocat/Hello-World",
            ValidatedGitHubRepo(
                owner="another-owner",
                repo="Hello-World",
                canonical_url="https://github.com/octocat/Hello-World",
                original_url="https://github.com/octocat/Hello-World",
            ),
            ValidatedGitHubRepo(
                owner="octocat",
                repo="Hello-World",
                canonical_url="https://evil.example.com/octocat/Hello-World",
                original_url="https://evil.example.com/octocat/Hello-World",
            ),
        ]
        for invalid_repo in invalid_repositories:
            with self.subTest(repo=invalid_repo):
                with self.assertRaises(InvalidRepositoryError):
                    with clone_repository(invalid_repo):  # type: ignore[arg-type]
                        self.fail("Invalid input unexpectedly cloned.")
        preflight.assert_not_called()

    @patch("ingestion.repository_cloner.Repo.clone_from")
    @patch("ingestion.repository_cloner.check_github_repository")
    def test_rejects_repository_over_size_limit_before_clone(
        self,
        preflight: Mock,
        clone_from: Mock,
    ) -> None:
        preflight.return_value = _make_preflight_result(size_kb=1001)

        with self.assertRaises(RepositoryTooLargeError):
            with clone_repository(_make_repo(), max_size_kb=1000):
                self.fail("Oversized repository unexpectedly cloned.")

        clone_from.assert_not_called()

    @patch("ingestion.repository_cloner.check_github_repository")
    def test_maps_preflight_network_and_repository_errors(
        self,
        preflight: Mock,
    ) -> None:
        preflight.side_effect = GitHubNetworkError("GitHub is unreachable")
        with self.assertRaises(RepositoryCloneNetworkError):
            with clone_repository(_make_repo()):
                self.fail("Network failure unexpectedly cloned.")

        preflight.side_effect = RepositoryNotFoundOrPrivateError("Repository unavailable")
        with self.assertRaises(InvalidRepositoryError):
            with clone_repository(_make_repo()):
                self.fail("Unavailable repository unexpectedly cloned.")

    @patch("ingestion.repository_cloner.Repo.clone_from")
    @patch("ingestion.repository_cloner.check_github_repository")
    def test_maps_git_network_timeout_and_clone_failures(
        self,
        preflight: Mock,
        clone_from: Mock,
    ) -> None:
        preflight.return_value = _make_preflight_result()
        clone_from.side_effect = GitCommandError(
            "git clone",
            128,
            stderr="fatal: unable to access URL: Could not resolve host",
        )
        with self.assertRaises(RepositoryCloneNetworkError):
            with clone_repository(_make_repo()):
                self.fail("Network failure unexpectedly cloned.")

        clone_from.side_effect = GitCommandError(
            "git clone",
            128,
            stderr="Operation too slow. Transfer timed out.",
        )
        with self.assertRaises(RepositoryCloneTimeoutError):
            with clone_repository(_make_repo()):
                self.fail("Timed out clone unexpectedly succeeded.")

        clone_from.side_effect = GitCommandError(
            "git clone",
            128,
            stderr="fatal: unexpected object response",
        )
        with self.assertRaises(RepositoryCloneFailureError):
            with clone_repository(_make_repo()):
                self.fail("Git failure unexpectedly succeeded.")

    @patch("ingestion.repository_cloner.Repo.clone_from")
    @patch("ingestion.repository_cloner.check_github_repository")
    def test_temporary_directory_is_removed_when_clone_fails(
        self,
        preflight: Mock,
        clone_from: Mock,
    ) -> None:
        preflight.return_value = _make_preflight_result()
        temporary_path: Path | None = None

        def fail_clone(_: str, clone_path: str, **__: object) -> None:
            nonlocal temporary_path
            temporary_path = Path(clone_path).parent
            raise GitCommandError("git clone", 128, stderr="fatal: clone failed")

        clone_from.side_effect = fail_clone
        with self.assertRaises(RepositoryCloneFailureError):
            with clone_repository(_make_repo()):
                self.fail("Failed clone unexpectedly succeeded.")

        assert temporary_path is not None
        self.assertFalse(temporary_path.exists())

    def test_rejects_invalid_timeout_and_size_limit(self) -> None:
        for kwargs in (
            {"timeout": 0},
            {"timeout": float("inf")},
            {"timeout": True},
            {"max_size_kb": 0},
            {"max_size_kb": True},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    with clone_repository(_make_repo(), **kwargs):  # type: ignore[arg-type]
                        self.fail("Invalid options unexpectedly cloned.")


if __name__ == "__main__":
    unittest.main()
