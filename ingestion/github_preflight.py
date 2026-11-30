"""Unauthenticated GitHub REST API pre-flight checks for validated repositories."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, NoReturn

import httpx

from ingestion.url_validator import (
    InvalidRepositoryURLError,
    ValidatedGitHubRepo,
    validate_github_url,
)

GITHUB_API_BASE_URL = "https://api.github.com"
DEFAULT_TIMEOUT_SECONDS = 10.0
_API_HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "RepoLens",
}


@dataclass(frozen=True, slots=True)
class RateLimitInfo:
    """Rate-limit metadata parsed from GitHub REST API response headers."""

    limit: int | None = None
    remaining: int | None = None
    used: int | None = None
    reset_timestamp: int | None = None
    resource: str | None = None
    retry_after_seconds: int | None = None


@dataclass(frozen=True, slots=True)
class GitHubRepoPreflightResult:
    """Structured outcome of an unauthenticated GitHub repository pre-flight check."""

    repo: ValidatedGitHubRepo
    api_url: str
    exists: bool
    is_public: bool
    visibility: str
    size_kb: int
    rate_limit: RateLimitInfo


class GitHubPreflightError(RuntimeError):
    """Base exception for GitHub pre-flight check failures."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        rate_limit: RateLimitInfo | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.rate_limit = rate_limit


class RepositoryNotFoundOrPrivateError(GitHubPreflightError):
    """Raised when a repository does not exist or is private/inaccessible without auth."""


class GitHubRateLimitError(GitHubPreflightError):
    """Raised when GitHub API rejects the request due to primary or secondary rate limits."""


class GitHubServerError(GitHubPreflightError):
    """Raised when GitHub API returns a 5xx server error."""


class GitHubNetworkError(GitHubPreflightError):
    """Raised on request timeouts or network/transport failures."""


def _validate_and_build_api_url(repo: ValidatedGitHubRepo) -> tuple[ValidatedGitHubRepo, str]:
    """Re-validate repo object and construct the fixed GitHub API repository endpoint."""
    if not isinstance(repo, ValidatedGitHubRepo):
        raise InvalidRepositoryURLError(
            "Expected a ValidatedGitHubRepo instance from URL validation."
        )

    validated = validate_github_url(repo.canonical_url)
    if validated.owner != repo.owner or validated.repo != repo.repo:
        raise InvalidRepositoryURLError(
            "ValidatedGitHubRepo owner/repo does not match its canonical URL."
        )

    api_url = f"{GITHUB_API_BASE_URL}/repos/{validated.owner}/{validated.repo}"
    return validated, api_url


def _parse_optional_int(value: str | None) -> int | None:
    """Parse an ASCII non-negative integer header value, returning None if invalid."""
    if value is None:
        return None
    stripped = value.strip()
    if not stripped or not stripped.isascii() or not stripped.isdigit():
        return None
    try:
        return int(stripped)
    except ValueError:
        return None


def _parse_rate_limit_headers(headers: httpx.Headers) -> RateLimitInfo:
    """Extract GitHub rate-limit headers safely without raising on missing/bad values."""
    resource_raw = headers.get("X-RateLimit-Resource")
    resource = resource_raw.strip() if resource_raw and resource_raw.strip() else None

    return RateLimitInfo(
        limit=_parse_optional_int(headers.get("X-RateLimit-Limit")),
        remaining=_parse_optional_int(headers.get("X-RateLimit-Remaining")),
        used=_parse_optional_int(headers.get("X-RateLimit-Used")),
        reset_timestamp=_parse_optional_int(headers.get("X-RateLimit-Reset")),
        resource=resource,
        retry_after_seconds=_parse_optional_int(headers.get("Retry-After")),
    )


def _extract_error_message(response: httpx.Response) -> str:
    """Extract optional 'message' string from a GitHub JSON error response."""
    try:
        payload = response.json()
    except ValueError:
        return ""
    if isinstance(payload, dict) and isinstance(payload.get("message"), str):
        return payload["message"]
    return ""


def _is_rate_limited(response: httpx.Response, rate_limit: RateLimitInfo) -> bool:
    """Determine whether a 403/429 response indicates a GitHub API rate limit."""
    if response.status_code == 429:
        return True
    if response.status_code != 403:
        return False
    if rate_limit.remaining == 0 or rate_limit.retry_after_seconds is not None:
        return True
    message = _extract_error_message(response).lower()
    return "rate limit" in message


def _handle_non_ok_response(
    response: httpx.Response,
    rate_limit: RateLimitInfo,
    api_url: str,
) -> NoReturn:
    """Map non-200 HTTP responses to structured pre-flight exceptions."""
    status = response.status_code
    api_message = _extract_error_message(response)
    detail = f" ({api_message})" if api_message else ""

    if status == 404:
        raise RepositoryNotFoundOrPrivateError(
            f"Repository not found or is private/inaccessible without authentication: {api_url}{detail}",
            status_code=status,
            rate_limit=rate_limit,
        )

    if _is_rate_limited(response, rate_limit):
        raise GitHubRateLimitError(
            f"GitHub API rate limit exceeded (HTTP {status}) for {api_url}{detail}",
            status_code=status,
            rate_limit=rate_limit,
        )

    if status == 403:
        raise GitHubPreflightError(
            f"GitHub API rejected request with HTTP 403 Forbidden for {api_url}{detail}",
            status_code=status,
            rate_limit=rate_limit,
        )

    if 300 <= status < 400:
        raise GitHubPreflightError(
            f"GitHub API returned redirect HTTP {status} for {api_url}; redirects are not followed.",
            status_code=status,
            rate_limit=rate_limit,
        )

    if 500 <= status < 600:
        raise GitHubServerError(
            f"GitHub API server error (HTTP {status}) for {api_url}{detail}",
            status_code=status,
            rate_limit=rate_limit,
        )

    raise GitHubPreflightError(
        f"Unexpected GitHub API response HTTP {status} for {api_url}{detail}",
        status_code=status,
        rate_limit=rate_limit,
    )


def _parse_success_payload(
    response: httpx.Response,
    validated_repo: ValidatedGitHubRepo,
    api_url: str,
    rate_limit: RateLimitInfo,
) -> GitHubRepoPreflightResult:
    """Validate and extract repository metadata from a 200 OK GitHub API response."""
    try:
        payload: Any = response.json()
    except ValueError as exc:
        raise GitHubPreflightError(
            f"GitHub API returned invalid JSON for {api_url}.",
            status_code=response.status_code,
            rate_limit=rate_limit,
        ) from exc

    if not isinstance(payload, dict):
        raise GitHubPreflightError(
            f"GitHub API returned unexpected payload type for {api_url}.",
            status_code=response.status_code,
            rate_limit=rate_limit,
        )

    is_private = payload.get("private")
    if not isinstance(is_private, bool):
        raise GitHubPreflightError(
            f"GitHub API response missing valid boolean 'private' field for {api_url}.",
            status_code=response.status_code,
            rate_limit=rate_limit,
        )

    raw_visibility = payload.get("visibility")
    if raw_visibility is not None and not isinstance(raw_visibility, str):
        raise GitHubPreflightError(
            f"GitHub API response has invalid 'visibility' field for {api_url}.",
            status_code=response.status_code,
            rate_limit=rate_limit,
        )

    visibility = (
        raw_visibility.strip().lower()
        if isinstance(raw_visibility, str) and raw_visibility.strip()
        else ("private" if is_private else "public")
    )

    if is_private or visibility != "public":
        raise RepositoryNotFoundOrPrivateError(
            f"Repository is private or non-public ({visibility}) and cannot be accessed without authentication: {api_url}",
            status_code=response.status_code,
            rate_limit=rate_limit,
        )

    size_kb = payload.get("size")
    if not isinstance(size_kb, int) or isinstance(size_kb, bool) or size_kb < 0:
        raise GitHubPreflightError(
            f"GitHub API response missing valid non-negative integer 'size' for {api_url}.",
            status_code=response.status_code,
            rate_limit=rate_limit,
        )

    return GitHubRepoPreflightResult(
        repo=validated_repo,
        api_url=api_url,
        exists=True,
        is_public=True,
        visibility=visibility,
        size_kb=size_kb,
        rate_limit=rate_limit,
    )


def check_github_repository(
    repo: ValidatedGitHubRepo,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    client: httpx.Client | None = None,
) -> GitHubRepoPreflightResult:
    """Perform an unauthenticated pre-flight check against GitHub's repository REST API.

    Re-validates ``repo`` via :mod:`ingestion.url_validator`, calls the fixed endpoint
    ``https://api.github.com/repos/{owner}/{repo}`` without following redirects, and
    returns repository visibility, size in KB, and rate-limit header metadata.
    """
    if (
        isinstance(timeout, bool)
        or not isinstance(timeout, (int, float))
        or not math.isfinite(timeout)
        or timeout <= 0
    ):
        raise ValueError("Timeout must be a finite, positive number of seconds.")

    validated_repo, api_url = _validate_and_build_api_url(repo)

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
        raise GitHubNetworkError(
            f"Timed out after {timeout}s contacting GitHub API for {api_url}."
        ) from exc
    except httpx.RequestError as exc:
        raise GitHubNetworkError(
            f"Network error contacting GitHub API for {api_url}: {exc}"
        ) from exc

    rate_limit = _parse_rate_limit_headers(response.headers)
    if response.status_code != 200:
        _handle_non_ok_response(response, rate_limit, api_url)

    return _parse_success_payload(response, validated_repo, api_url, rate_limit)
