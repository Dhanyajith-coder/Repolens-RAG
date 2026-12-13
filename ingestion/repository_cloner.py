"""Secure, temporary GitHub repository cloning for RepoLens ingestion."""

from __future__ import annotations

from contextlib import contextmanager
import math
from pathlib import Path
import re
import tempfile
from typing import Iterator

from git import Repo
from git.exc import GitError

from ingestion.github_preflight import (
    DEFAULT_TIMEOUT_SECONDS,
    GitHubNetworkError,
    GitHubPreflightError,
    RepositoryNotFoundOrPrivateError,
    check_github_repository,
)
from ingestion.url_validator import (
    InvalidRepositoryURLError,
    ValidatedGitHubRepo,
    validate_github_url,
)

DEFAULT_CLONE_TIMEOUT_SECONDS = 120.0
MAX_REPOSITORY_SIZE_KB = 500_000
_MIN_TRANSFER_SPEED_BYTES_PER_SECOND = 1024
_COMMIT_SHA_RE = re.compile(r"[0-9a-fA-F]{40}")


class RepositoryCloneError(RuntimeError):
    """Base exception for repository cloning failures."""


class InvalidRepositoryError(RepositoryCloneError):
    """Raised when a repository is invalid, missing, or not publicly accessible."""


class RepositoryCloneNetworkError(RepositoryCloneError):
    """Raised when a network error prevents repository cloning."""


class RepositoryCloneTimeoutError(RepositoryCloneNetworkError):
    """Raised when the Git transfer exceeds its configured network timeout."""


class RepositoryTooLargeError(RepositoryCloneError):
    """Raised when GitHub reports a repository larger than the configured limit."""


class RepositoryCloneFailureError(RepositoryCloneError):
    """Raised when Git fails to clone an otherwise valid repository."""


def _validate_repository(repo: ValidatedGitHubRepo) -> ValidatedGitHubRepo:
    """Ensure the supplied object is a consistent validated GitHub repository."""
    if not isinstance(repo, ValidatedGitHubRepo):
        raise InvalidRepositoryError(
            "Expected a ValidatedGitHubRepo instance from URL validation."
        )

    try:
        validated = validate_github_url(repo.canonical_url)
    except InvalidRepositoryURLError as exc:
        raise InvalidRepositoryError(f"Invalid GitHub repository: {exc}") from exc

    if validated.owner != repo.owner or validated.repo != repo.repo:
        raise InvalidRepositoryError(
            "Validated repository owner and name do not match its canonical URL."
        )
    return validated


def _clone_failure(repo: ValidatedGitHubRepo, error: GitError) -> RepositoryCloneError:
    """Classify GitPython errors into stable, user-facing clone exceptions."""
    details = str(getattr(error, "stderr", None) or error)
    normalized = details.lower()

    if any(marker in normalized for marker in ("operation too slow", "timed out", "timeout")):
        return RepositoryCloneTimeoutError(
            f"Timed out while cloning {repo.canonical_url}: {details[:500]}"
        )
    if any(
        marker in normalized
        for marker in (
            "could not resolve",
            "failed to connect",
            "connection refused",
            "connection timed out",
            "network is unreachable",
            "unable to access",
        )
    ):
        return RepositoryCloneNetworkError(
            f"Network error while cloning {repo.canonical_url}: {details[:500]}"
        )
    if any(
        marker in normalized
        for marker in (
            "repository not found",
            "does not appear to be a git repository",
            "could not read from remote repository",
        )
    ):
        return InvalidRepositoryError(
            f"GitHub repository is missing or inaccessible: {repo.canonical_url}"
        )
    return RepositoryCloneFailureError(
        f"Git clone failed for {repo.canonical_url}: {details[:500]}"
    )


@contextmanager
def clone_repository(
    repo: ValidatedGitHubRepo,
    *,
    timeout: float = DEFAULT_CLONE_TIMEOUT_SECONDS,
    max_size_kb: int = MAX_REPOSITORY_SIZE_KB,
    commit_sha: str | None = None,
) -> Iterator[Repo]:
    """Clone a public GitHub repository into a temporary directory.

    The returned GitPython Repo is valid only inside the context manager. Its
    temporary directory is removed on exit, including when cloning or use fails.
    ``timeout`` bounds connection setup and low-speed transfers, not total clone time.
    """
    if (
        isinstance(timeout, bool)
        or not isinstance(timeout, (int, float))
        or not math.isfinite(timeout)
        or timeout <= 0
    ):
        raise ValueError("Timeout must be a finite, positive number of seconds.")
    if isinstance(max_size_kb, bool) or not isinstance(max_size_kb, int) or max_size_kb <= 0:
        raise ValueError("max_size_kb must be a positive integer.")
    if commit_sha is not None and (
        not isinstance(commit_sha, str) or _COMMIT_SHA_RE.fullmatch(commit_sha) is None
    ):
        raise ValueError("commit_sha must be a full 40-character hexadecimal SHA.")

    validated = _validate_repository(repo)
    try:
        preflight = check_github_repository(
            validated,
            timeout=min(timeout, DEFAULT_TIMEOUT_SECONDS),
        )
    except GitHubNetworkError as exc:
        raise RepositoryCloneNetworkError(
            f"Network error checking {validated.canonical_url}: {exc}"
        ) from exc
    except RepositoryNotFoundOrPrivateError as exc:
        raise InvalidRepositoryError(
            f"GitHub repository is missing or not public: {validated.canonical_url}"
        ) from exc
    except GitHubPreflightError as exc:
        raise RepositoryCloneError(
            f"GitHub pre-flight check failed for {validated.canonical_url}: {exc}"
        ) from exc

    if preflight.size_kb > max_size_kb:
        raise RepositoryTooLargeError(
            f"Repository size {preflight.size_kb} KB exceeds the {max_size_kb} KB limit."
        )

    transfer_timeout = math.ceil(timeout)
    with tempfile.TemporaryDirectory(prefix="repolens-clone-") as temporary_directory:
        temporary_path = Path(temporary_directory)
        clone_path = temporary_path / "repository"
        hooks_path = temporary_path / "empty-hooks"
        template_path = temporary_path / "empty-template"
        hooks_path.mkdir()
        template_path.mkdir()
        empty_git_config = temporary_path / "empty.gitconfig"
        empty_git_config.touch()

        git_environment = {
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": str(empty_git_config),
            "GIT_CONFIG_COUNT": "6",
            "GIT_CONFIG_KEY_0": "core.hooksPath",
            "GIT_CONFIG_VALUE_0": str(hooks_path),
            "GIT_CONFIG_KEY_1": "protocol.file.allow",
            "GIT_CONFIG_VALUE_1": "never",
            "GIT_CONFIG_KEY_2": "http.followRedirects",
            "GIT_CONFIG_VALUE_2": "false",
            "GIT_CONFIG_KEY_3": "http.connectTimeout",
            "GIT_CONFIG_VALUE_3": str(transfer_timeout),
            "GIT_CONFIG_KEY_4": "http.lowSpeedLimit",
            "GIT_CONFIG_VALUE_4": str(_MIN_TRANSFER_SPEED_BYTES_PER_SECOND),
            "GIT_CONFIG_KEY_5": "http.lowSpeedTime",
            "GIT_CONFIG_VALUE_5": str(transfer_timeout),
            "GIT_ALLOW_PROTOCOL": "https",
            "GIT_TEMPLATE_DIR": str(template_path),
            "GIT_TERMINAL_PROMPT": "0",
            "GCM_INTERACTIVE": "Never",
        }
        clone_options = [
            "--depth=1",
            "--no-recurse-submodules",
        ]

        try:
            cloned_repo = Repo.clone_from(
                validated.canonical_url,
                str(clone_path),
                multi_options=clone_options,
                env=git_environment,
            )
        except GitError as exc:
            raise _clone_failure(validated, exc) from exc
        except OSError as exc:
            raise RepositoryCloneFailureError(
                f"Unable to create the temporary clone for {validated.canonical_url}: {exc}"
            ) from exc

        try:
            if commit_sha is not None:
                previous_environment = cloned_repo.git.update_environment(**git_environment)
                try:
                    cloned_repo.git.fetch("--depth=1", "origin", commit_sha)
                    cloned_repo.git.checkout("--detach", commit_sha)
                except GitError as exc:
                    raise _clone_failure(validated, exc) from exc
                finally:
                    cloned_repo.git.update_environment(**previous_environment)

            yield cloned_repo
        finally:
            cloned_repo.close()
