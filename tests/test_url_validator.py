"""Unit tests for GitHub repository URL and security validation."""

import unittest

from ingestion import (
    InvalidRepositoryURLError,
    ValidatedGitHubRepo,
    normalize_github_url,
    validate_github_url,
)


class TestGitHubURLValidatorPositive(unittest.TestCase):
    """Positive validation and normalization test cases."""

    def test_standard_https_url(self) -> None:
        result = validate_github_url("https://github.com/Dhanyajith-coder/Repolens-RAG")
        self.assertIsInstance(result, ValidatedGitHubRepo)
        self.assertEqual(result.owner, "Dhanyajith-coder")
        self.assertEqual(result.repo, "Repolens-RAG")
        self.assertEqual(
            result.canonical_url,
            "https://github.com/Dhanyajith-coder/Repolens-RAG",
        )

    def test_strips_git_suffix(self) -> None:
        result = validate_github_url(
            "https://github.com/Dhanyajith-coder/Repolens-RAG.git"
        )
        self.assertEqual(result.owner, "Dhanyajith-coder")
        self.assertEqual(result.repo, "Repolens-RAG")
        self.assertEqual(
            result.canonical_url,
            "https://github.com/Dhanyajith-coder/Repolens-RAG",
        )

    def test_strips_uppercase_git_suffix_and_trailing_slash(self) -> None:
        self.assertEqual(
            normalize_github_url("https://github.com/owner/repo/"),
            "https://github.com/owner/repo",
        )
        self.assertEqual(
            normalize_github_url("https://github.com/owner/repo.GIT"),
            "https://github.com/owner/repo",
        )

    def test_normalizes_uppercase_scheme_and_host(self) -> None:
        result = validate_github_url("HTTPS://GitHub.COM/octocat/Hello-World.git")
        self.assertEqual(result.owner, "octocat")
        self.assertEqual(result.repo, "Hello-World")
        self.assertEqual(result.canonical_url, "https://github.com/octocat/Hello-World")

    def test_allows_valid_owner_and_repo_characters(self) -> None:
        result = validate_github_url("https://github.com/a1-b2/repo_name.v1-beta")
        self.assertEqual(result.owner, "a1-b2")
        self.assertEqual(result.repo, "repo_name.v1-beta")
        self.assertEqual(
            result.canonical_url,
            "https://github.com/a1-b2/repo_name.v1-beta",
        )

    def test_trims_outer_ascii_spaces(self) -> None:
        result = validate_github_url("  https://github.com/octocat/Spoon-Knife  ")
        self.assertEqual(result.canonical_url, "https://github.com/octocat/Spoon-Knife")

    def test_model_is_frozen(self) -> None:
        result = validate_github_url("https://github.com/octocat/Spoon-Knife")
        with self.assertRaises(Exception):
            result.owner = "other"  # type: ignore[misc]


class TestGitHubURLValidatorNegative(unittest.TestCase):
    """Negative functional and security validation test cases."""

    def _assert_rejected(self, bad_url: object) -> None:
        with self.subTest(bad_url=bad_url):
            with self.assertRaises(InvalidRepositoryURLError):
                validate_github_url(bad_url)  # type: ignore[arg-type]

    def test_rejects_non_string_and_empty_inputs(self) -> None:
        for bad in [None, 123, "", "   ", "not-a-url"]:
            self._assert_rejected(bad)

    def test_rejects_disallowed_schemes_and_scp_urls(self) -> None:
        for bad in [
            "http://github.com/owner/repo",
            "http://github.com/owner/repo.git",
            "ssh://git@github.com/owner/repo.git",
            "git://github.com/owner/repo.git",
            "ftp://github.com/owner/repo",
            "file:///C:/Users/repo",
            "file://localhost/etc/passwd",
            "javascript:alert(1)",
            "git@github.com:owner/repo.git",
            "git@github.com:owner/repo",
        ]:
            self._assert_rejected(bad)

    def test_rejects_non_github_hosts_and_ssrf_targets(self) -> None:
        for bad in [
            "https://gitlab.com/owner/repo",
            "https://bitbucket.org/owner/repo",
            "https://www.github.com/owner/repo",
            "https://api.github.com/owner/repo",
            "https://raw.githubusercontent.com/owner/repo",
            "https://gist.github.com/owner/repo",
            "https://github.com.evil.com/owner/repo",
            "https://evilgithub.com/owner/repo",
            "https://github.com./owner/repo",
            "https://localhost/owner/repo",
            "https://127.0.0.1/owner/repo",
            "https://169.254.169.254/latest/meta-data",
            "https://10.0.0.1/owner/repo",
            "https://[::1]/owner/repo",
            "https://ɡithub.com/owner/repo",
        ]:
            self._assert_rejected(bad)

    def test_rejects_custom_ports_and_embedded_credentials(self) -> None:
        for bad in [
            "https://github.com:443/owner/repo",
            "https://github.com:8443/owner/repo",
            "https://github.com:/owner/repo",
            "https://user:pass@github.com/owner/repo",
            "https://ghp_secret123@github.com/owner/repo",
            "https://@github.com/owner/repo",
        ]:
            self._assert_rejected(bad)

    def test_rejects_malformed_paths_and_traversal_attempts(self) -> None:
        for bad in [
            "https://github.com",
            "https://github.com/",
            "https://github.com/owner",
            "https://github.com/owner/",
            "https://github.com/owner/repo/tree/main",
            "https://github.com/owner/repo/blob/main/README.md",
            "https://github.com/owner/repo/issues",
            "https://github.com//owner/repo",
            "https://github.com/owner//repo",
            "https://github.com/owner/repo//",
            "https://github.com/owner/..",
            "https://github.com/owner/.",
            "https://github.com/../owner/repo",
            "https://github.com/owner/../other",
            "https://github.com/owner/repo%2f..%2fsecret",
            "https://github.com/owner/%2e%2e",
            "https://github.com/owner/.git",
            "https://github.com\\owner\\repo",
            "https://github.com\\@evil.com/owner/repo",
        ]:
            self._assert_rejected(bad)

    def test_rejects_query_strings_and_fragments(self) -> None:
        for bad in [
            "https://github.com/owner/repo?tab=readme-ov-file",
            "https://github.com/owner/repo?",
            "https://github.com/owner/repo#readme",
            "https://github.com/owner/repo#",
        ]:
            self._assert_rejected(bad)

    def test_rejects_control_chars_whitespace_and_shell_metacharacters(self) -> None:
        for bad in [
            "https://github.com/owner/repo\n",
            "https://github.com/owner/repo\r\n",
            "https://github.com/owner/repo\t",
            "https://github.com/owner/repo\x00",
            "https://github.com/owner/repo\u200b",
            "https://github.com/owner/re po",
            "https://github.com/owner/repo;id",
            "https://github.com/owner/repo|whoami",
            "https://github.com/owner/repo&calc",
            "https://github.com/owner/repo$HOME",
            "https://github.com/owner/repo`id`",
        ]:
            self._assert_rejected(bad)

    def test_rejects_invalid_github_owner_or_repo_names(self) -> None:
        for bad in [
            "https://github.com/-bad/repo",
            "https://github.com/bad-/repo",
            "https://github.com/bad--owner/repo",
            f"https://github.com/{'a' * 40}/repo",
            f"https://github.com/owner/{'r' * 101}",
        ]:
            self._assert_rejected(bad)

    def test_rejects_overly_long_url(self) -> None:
        long_url = "https://github.com/owner/" + ("a" * 2050)
        self._assert_rejected(long_url)


if __name__ == "__main__":
    unittest.main()
