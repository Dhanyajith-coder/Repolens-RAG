"""Extract sanitized text content directly from Git blobs."""

from __future__ import annotations

from dataclasses import dataclass
import os

from git import Blob, Repo
from git.exc import BadName, BadObject, GitError

from ingestion.file_filter import FileFilterResult, filter_files
from ingestion.git_tree_reader import (
    GitTreeEntry,
    _open_repository,
    read_git_tree,
)
from ingestion.secret_scanner import SecretFinding, scan_and_redact_secrets


class FileContentExtractionError(RuntimeError):
    """Raised when a requested commit blob cannot be verified or read."""


class InvalidFilteredFilesError(ValueError):
    """Raised when extraction input contains files not selected by the filter."""


@dataclass(frozen=True, slots=True)
class ExtractedFileContent:
    """Sanitized text and its immutable Git identity."""

    path: str
    commit_sha: str
    blob_sha: str
    content: str
    secret_findings: list[SecretFinding]


@dataclass(frozen=True, slots=True)
class ExcludedFileContent:
    """A file skipped during filtering or content decoding."""

    path: str
    commit_sha: str
    blob_sha: str
    reason: str


@dataclass(frozen=True, slots=True)
class FileContentExtractionResult:
    """Sanitized files and metadata-only exclusion reasons."""

    extracted: list[ExtractedFileContent]
    excluded: list[ExcludedFileContent]


def _validate_filtered_entries(
    filtered_files: FileFilterResult,
    allowed_entries: dict[str, GitTreeEntry],
) -> list[GitTreeEntry]:
    if not isinstance(filtered_files, FileFilterResult):
        raise InvalidFilteredFilesError(
            "filtered_files must be the result of filter_files()."
        )

    selected: list[GitTreeEntry] = []
    seen_paths: set[str] = set()
    for entry in filtered_files.included:
        if not isinstance(entry, GitTreeEntry):
            raise InvalidFilteredFilesError(
                "filtered_files.included must contain only GitTreeEntry objects."
            )
        if entry.path in seen_paths:
            raise InvalidFilteredFilesError(
                "filtered_files.included must not contain duplicate paths."
            )
        if allowed_entries.get(entry.path) != entry:
            raise InvalidFilteredFilesError(
                "Every included file must match a file selected at the requested commit."
            )
        seen_paths.add(entry.path)
        selected.append(entry)
    return selected


def extract_file_contents(
    repository: Repo | str | os.PathLike[str],
    commit_sha: str,
    filtered_files: FileFilterResult,
) -> FileContentExtractionResult:
    """Read selected text files from the exact commit and redact secrets.

    No working-tree paths are opened. Only sanitized text is returned; raw blob
    bytes and decoded text remain local to this function.
    """
    if not isinstance(filtered_files, FileFilterResult):
        raise InvalidFilteredFilesError(
            "filtered_files must be the result of filter_files()."
        )

    owns_repository = not isinstance(repository, Repo)
    git_repo = _open_repository(repository)
    try:
        tree_entries = read_git_tree(git_repo, commit_sha)
        canonical_filter_result = filter_files(
            tree_entries,
            max_file_size_bytes=filtered_files.max_file_size_bytes,
        )
        allowed_entries = {
            entry.path: entry for entry in canonical_filter_result.included
        }
        selected_entries = _validate_filtered_entries(
            filtered_files,
            allowed_entries,
        )

        normalized_commit_sha = commit_sha.lower()
        extracted: list[ExtractedFileContent] = []
        excluded = [
            ExcludedFileContent(
                path=item.entry.path,
                commit_sha=normalized_commit_sha,
                blob_sha=item.entry.blob_sha,
                reason=item.reason,
            )
            for item in canonical_filter_result.excluded
        ]

        try:
            commit = git_repo.commit(normalized_commit_sha)
            if commit.hexsha.lower() != normalized_commit_sha:
                raise FileContentExtractionError(
                    "The requested SHA does not identify the exact commit."
                )
        except FileContentExtractionError:
            raise
        except (BadName, BadObject, GitError, ValueError) as exc:
            raise FileContentExtractionError(
                "Unable to resolve the requested commit."
            ) from exc

        for entry in selected_entries:
            try:
                blob = commit.tree / entry.path
                if not isinstance(blob, Blob) or blob.path != entry.path:
                    raise FileContentExtractionError(
                        "The requested path does not resolve to a Git blob."
                    )
                if blob.hexsha.lower() != entry.blob_sha.lower():
                    raise FileContentExtractionError(
                        "The blob SHA does not match the requested commit and path."
                    )
                blob_bytes = blob.data_stream.read()
            except FileContentExtractionError:
                raise
            except (BadName, BadObject, GitError, OSError, ValueError) as exc:
                raise FileContentExtractionError(
                    "Unable to read a verified blob from the requested commit."
                ) from exc

            if b"\x00" in blob_bytes:
                excluded.append(
                    ExcludedFileContent(
                        path=entry.path,
                        commit_sha=normalized_commit_sha,
                        blob_sha=entry.blob_sha,
                        reason="binary content (NUL byte detected)",
                    )
                )
                continue

            try:
                content = blob_bytes.decode("utf-8", errors="strict")
            except UnicodeDecodeError:
                excluded.append(
                    ExcludedFileContent(
                        path=entry.path,
                        commit_sha=normalized_commit_sha,
                        blob_sha=entry.blob_sha,
                        reason="content is not valid UTF-8",
                    )
                )
                continue

            scan_result = scan_and_redact_secrets(content)
            extracted.append(
                ExtractedFileContent(
                    path=entry.path,
                    commit_sha=normalized_commit_sha,
                    blob_sha=entry.blob_sha,
                    content=scan_result.sanitized_content,
                    secret_findings=scan_result.findings,
                )
            )
    finally:
        if owns_repository:
            git_repo.close()

    return FileContentExtractionResult(extracted=extracted, excluded=excluded)
