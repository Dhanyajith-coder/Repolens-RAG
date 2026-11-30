"""Repository ingestion package."""

from ingestion.github_preflight import (
    GitHubNetworkError,
    GitHubPreflightError,
    GitHubRateLimitError,
    GitHubRepoPreflightResult,
    GitHubServerError,
    RateLimitInfo,
    RepositoryNotFoundOrPrivateError,
    check_github_repository,
)
from ingestion.url_validator import (
    InvalidRepositoryURLError,
    ValidatedGitHubRepo,
    normalize_github_url,
    validate_github_url,
)

__all__ = [
    "GitHubNetworkError",
    "GitHubPreflightError",
    "GitHubRateLimitError",
    "GitHubRepoPreflightResult",
    "GitHubServerError",
    "InvalidRepositoryURLError",
    "RateLimitInfo",
    "RepositoryNotFoundOrPrivateError",
    "ValidatedGitHubRepo",
    "check_github_repository",
    "normalize_github_url",
    "validate_github_url",
]
