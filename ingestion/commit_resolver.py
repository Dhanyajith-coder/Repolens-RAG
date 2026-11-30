"""Resolve GitHub branches, tags, and commit identifiers to full commit SHAs."""

from __future__ import annotations

import math
import re
import unicodedata
from urllib.parse import quote

import httpx

from ingestion.github_preflight import (
    DEFAULT_TIMEOUT_SECONDS,
    GitHubPreflightError,
    _API_HEADERS,
    _extract_error_message,
    _is_rate_limited,
    _parse_rate_limit_headers,
    _validate_and_build_api_url,
)
from ingestion.url_validator import ValidatedGitHubRepo

_SHA_RE = re.compile(r"[0-9a-fA-F]{40}")
_FORBIDDEN_REF_CHARACTERS = frozenset(" ~^:?*[\\")
_MAX_GIT_REF_LENGTH = 1024


class CommitResolutionError(GitHubPreflightError):
    """Base exception for Git reference resolution failures."""


class InvalidGitReferenceError(CommitResolutionError):
    """Raised when a requested reference is invalid or GitHub rejects it."""


class CommitNotFoundError(CommitResolutionError):
    """Raised when the requested branch, tag, or commit does not exist."""


class CommitResolutionRateLimitError(CommitResolutionError):
    """Raised when GitHub rate-limits a commit lookup."""


class CommitResolutionNetworkError(CommitResolutionError):
    """Raised when a network error prevents commit resolution."""


class CommitResolutionTimeoutError(CommitResolutionNetworkError):
    """Raised when a commit lookup times out."""


class CommitResolutionServerError(CommitResolutionError):
    """Raised when GitHub returns a server error during commit resolution."""


class MalformedCommitResponseError(CommitResolutionError):
    """Raised when GitHub returns malformed commit data."""


def _validate_git_reference(requested_ref: str) -> None:
    """Reject malformed Git ref names before constructing an API request."""
    if not isinstance(requested_ref, str) or not requested_ref:
        raise InvalidGitReferenceError("Git reference must be a non-empty string.")
    if len(requested_ref) > _MAX_GIT_REF_LENGTH:
        raise InvalidGitReferenceError("Git reference exceeds the maximum allowed length.")
    if any(
        character.isspace()
        or unicodedata.category(character) in {"Cc", "Cf", "Cs"}
        or character in _FORBIDDEN_REF_CHARACTERS
        for character in requested_ref
    ):
        raise InvalidGitReferenceError("Git reference contains invalid characters.")
    if (
        requested_ref == "@"
        or requested_ref.startswith("/")
        or requested_ref.endswith("/")
        or "//" in requested_ref
        or ".." in requested_ref
        or "@{" in requested_ref
        or requested_ref.endswith(".")
    ):
        raise InvalidGitReferenceError("Git reference has an invalid format.")

    if any(
        component.startswith(".") or component.endswith(".lock")
        for component in requested_ref.split("/")
    ):
        raise InvalidGitReferenceError("Git reference has an invalid path component.")


def resolve_commit_sha(
    repo: ValidatedGitHubRepo,
    requested_ref: str,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    client: httpx.Client | None = None,
) -> str:
    """Resolve a branch, tag, or commit reference through the GitHub REST API."""
    if (
        isinstance(timeout, bool)
        or not isinstance(timeout, (int, float))
        or not math.isfinite(timeout)
        or timeout <= 0
    ):
        raise ValueError("Timeout must be a finite, positive number of seconds.")

    _validate_git_reference(requested_ref)
    _, repository_api_url = _validate_and_build_api_url(repo)
    encoded_ref = quote(requested_ref, safe="")
    api_url = f"{repository_api_url}/commits/{encoded_ref}"

    try:
        if client is None:
            with httpx.Client(timeout=timeout, follow_redirects=False) as owned_client:
                response = owned_client.get(
                    api_url,
                    headers=_API_HEADERS,
                    follow_redirects=False,
                )
        else:
            response = client.get(
                api_url,
                headers=_API_HEADERS,
                timeout=timeout,
                follow_redirects=False,
            )
    except httpx.TimeoutException as exc:
        raise CommitResolutionTimeoutError(
            f"Timed out after {timeout}s resolving {requested_ref!r} in {repository_api_url}."
        ) from exc
    except httpx.RequestError as exc:
        raise CommitResolutionNetworkError(
            f"Network error resolving {requested_ref!r} in {repository_api_url}: {exc}"
        ) from exc

    rate_limit = _parse_rate_limit_headers(response.headers)
    if response.status_code == 404:
        raise CommitNotFoundError(
            f"Git reference was not found: {api_url}",
            status_code=response.status_code,
            rate_limit=rate_limit,
        )
    if _is_rate_limited(response, rate_limit):
        raise CommitResolutionRateLimitError(
            f"GitHub API rate limit exceeded resolving {api_url}.",
            status_code=response.status_code,
            rate_limit=rate_limit,
        )
    if response.status_code == 422:
        detail = _extract_error_message(response)
        suffix = f" ({detail})" if detail else ""
        raise InvalidGitReferenceError(
            f"GitHub rejected the requested reference{suffix}",
            status_code=response.status_code,
            rate_limit=rate_limit,
        )
    if 300 <= response.status_code < 400:
        raise CommitResolutionError(
            f"GitHub API returned redirect HTTP {response.status_code}; redirects are not followed.",
            status_code=response.status_code,
            rate_limit=rate_limit,
        )
    if 500 <= response.status_code < 600:
        raise CommitResolutionServerError(
            f"GitHub API server error (HTTP {response.status_code}) resolving {api_url}.",
            status_code=response.status_code,
            rate_limit=rate_limit,
        )
    if response.status_code != 200:
        detail = _extract_error_message(response)
        suffix = f" ({detail})" if detail else ""
        raise CommitResolutionError(
            f"Unexpected GitHub API response HTTP {response.status_code} for {api_url}{suffix}",
            status_code=response.status_code,
            rate_limit=rate_limit,
        )

    try:
        payload = response.json()
    except ValueError as exc:
        raise MalformedCommitResponseError(
            f"GitHub API returned invalid JSON for {api_url}.",
            status_code=response.status_code,
            rate_limit=rate_limit,
        ) from exc

    if not isinstance(payload, dict):
        raise MalformedCommitResponseError(
            f"GitHub API returned an unexpected response for {api_url}.",
            status_code=response.status_code,
            rate_limit=rate_limit,
        )

    sha = payload.get("sha")
    if not isinstance(sha, str) or _SHA_RE.fullmatch(sha) is None:
        raise MalformedCommitResponseError(
            f"GitHub API response did not contain a valid 40-character commit SHA for {api_url}.",
            status_code=response.status_code,
            rate_limit=rate_limit,
        )

    return sha
