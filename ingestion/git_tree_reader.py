"""Read file metadata from a specific commit's Git tree."""

from __future__ import annotations

from dataclasses import dataclass
import os
import re

from git import Blob, Repo, Tree
from git.exc import (
    BadName,
    BadObject,
    GitError,
    InvalidGitRepositoryError as GitInvalidRepositoryError,
    NoSuchPathError,
)

_COMMIT_SHA_RE = re.compile(r"[0-9a-fA-F]{40}")


class GitTreeReaderError(RuntimeError):
    """Base exception for Git tree reading failures."""


class InvalidRepositoryPathError(GitTreeReaderError):
    """Raised when the supplied path is not a valid Git repository."""


class InvalidCommitSHAError(GitTreeReaderError):
    """Raised when the requested commit SHA is not a full 40-character SHA."""


class CommitNotFoundError(GitTreeReaderError):
    """Raised when the requested SHA does not identify a commit in the repository."""


class GitTreeReadError(GitTreeReaderError):
    """Raised when GitPython cannot read the requested commit tree."""


@dataclass(frozen=True, slots=True)
class GitTreeEntry:
    """Metadata for a blob in a commit tree; file contents are not loaded."""

    path: str
    blob_sha: str
    size: int
    mode: int


def _open_repository(repository: Repo | str | os.PathLike[str]) -> Repo:
    """Use an existing GitPython Repo or open a repository from its path."""
    if isinstance(repository, Repo):
        return repository
    if not isinstance(repository, (str, os.PathLike)):
        raise InvalidRepositoryPathError("Repository must be a GitPython Repo or path.")
    if isinstance(repository, str) and not repository.strip():
        raise InvalidRepositoryPathError("Repository path must not be empty.")

    try:
        return Repo(repository)
    except (GitInvalidRepositoryError, NoSuchPathError, OSError, GitError) as exc:
        raise InvalidRepositoryPathError(
            f"Unable to open Git repository at {os.fspath(repository)!r}."
        ) from exc


def _collect_blob_entries(tree: Tree, prefix: str = "") -> list[GitTreeEntry]:
    """Walk a tree recursively and collect blob metadata without loading contents."""
    entries: list[GitTreeEntry] = []
    for item in tree:
        path = f"{prefix}/{item.name}" if prefix else item.name
        if isinstance(item, Tree):
            entries.extend(_collect_blob_entries(item, path))
        elif isinstance(item, Blob):
            entries.append(
                GitTreeEntry(
                    path=path,
                    blob_sha=item.hexsha,
                    size=item.size,
                    mode=item.mode,
                )
            )
    return entries


def read_git_tree(
    repository: Repo | str | os.PathLike[str],
    commit_sha: str,
) -> list[GitTreeEntry]:
    """Return file metadata from the exact commit SHA without checking it out."""
    if not isinstance(commit_sha, str) or _COMMIT_SHA_RE.fullmatch(commit_sha) is None:
        raise InvalidCommitSHAError(
            "Commit SHA must be exactly 40 hexadecimal characters."
        )

    owns_repository = not isinstance(repository, Repo)
    git_repo = _open_repository(repository)
    normalized_sha = commit_sha.lower()
    try:
        try:
            commit = git_repo.commit(normalized_sha)
            if commit.hexsha.lower() != normalized_sha:
                raise CommitNotFoundError(
                    f"Commit {commit_sha} was not found in the repository."
                )
            tree = commit.tree
        except CommitNotFoundError:
            raise
        except (BadName, BadObject, ValueError) as exc:
            raise CommitNotFoundError(
                f"Commit {commit_sha} was not found in the repository."
            ) from exc
        except GitError as exc:
            raise GitTreeReadError(f"Unable to resolve commit {commit_sha}.") from exc

        try:
            return _collect_blob_entries(tree)
        except (BadObject, GitError, OSError, ValueError) as exc:
            raise GitTreeReadError(
                f"Unable to read the tree for commit {commit_sha}."
            ) from exc
    finally:
        if owns_repository:
            git_repo.close()
