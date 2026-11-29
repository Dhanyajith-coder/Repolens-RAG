"""GitHub repository URL parsing, normalization, and security validation."""

from __future__ import annotations

from dataclasses import dataclass
import ipaddress
import re
import unicodedata
from urllib.parse import SplitResult, urlsplit

GITHUB_HOST = "github.com"
MAX_URL_LENGTH = 2048

# GitHub usernames/orgs: 1-39 chars, alphanumeric or single internal hyphens.
_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")
# GitHub repository names (without .git): 1-100 chars of [A-Za-z0-9._-].
_REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_SCP_STYLE_RE = re.compile(r"^[^/\s@]+@[^/\s:]+:.+$")


class InvalidRepositoryURLError(ValueError):
    """Raised when a repository URL fails GitHub format or security validation."""


@dataclass(frozen=True, slots=True)
class ValidatedGitHubRepo:
    """Normalized representation of a validated GitHub repository URL."""

    owner: str
    repo: str
    canonical_url: str
    original_url: str


def _contains_control_or_unsafe_chars(value: str) -> bool:
    """Return True if value contains ASCII/Unicode control or format characters."""
    for ch in value:
        code = ord(ch)
        if code < 0x20 or code == 0x7F:
            return True
        if unicodedata.category(ch) in {"Cc", "Cf"}:
            return True
    return False


def _sanitize_and_check_raw(url: str) -> str:
    """Validate raw input type, length, and dangerous characters before parsing."""
    if not isinstance(url, str):
        raise InvalidRepositoryURLError("Repository URL must be a string.")

    if _contains_control_or_unsafe_chars(url):
        raise InvalidRepositoryURLError(
            "Repository URL contains control or non-printable characters."
        )

    cleaned = url.strip(" ")
    if not cleaned:
        raise InvalidRepositoryURLError("Repository URL must not be empty.")

    if len(cleaned) > MAX_URL_LENGTH:
        raise InvalidRepositoryURLError(
            f"Repository URL exceeds maximum length of {MAX_URL_LENGTH} characters."
        )

    if any(ch.isspace() for ch in cleaned):
        raise InvalidRepositoryURLError("Repository URL must not contain whitespace.")

    if "\\" in cleaned:
        raise InvalidRepositoryURLError("Repository URL must not contain backslashes.")

    if "%" in cleaned:
        raise InvalidRepositoryURLError(
            "Repository URL must not contain percent-encoded sequences."
        )

    if _SCP_STYLE_RE.match(cleaned):
        raise InvalidRepositoryURLError(
            "SCP-style Git URLs are not allowed; use an https://github.com/owner/repo URL."
        )

    return cleaned


def _validate_scheme_and_host(parsed: SplitResult) -> None:
    """Enforce strict HTTPS scheme and exact github.com host without credentials or ports."""
    if parsed.scheme.lower() != "https":
        raise InvalidRepositoryURLError("Only HTTPS GitHub URLs are allowed.")

    if not parsed.netloc:
        raise InvalidRepositoryURLError("Repository URL is missing host information.")

    if not parsed.netloc.isascii():
        raise InvalidRepositoryURLError("Repository host must contain only ASCII characters.")

    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise InvalidRepositoryURLError(
            "Embedded credentials or userinfo are not allowed in the URL."
        )

    if ":" in parsed.netloc:
        raise InvalidRepositoryURLError("Custom or explicit ports are not allowed.")

    try:
        port = parsed.port
    except ValueError as exc:
        raise InvalidRepositoryURLError("Malformed port in repository URL.") from exc
    if port is not None:
        raise InvalidRepositoryURLError("Custom or explicit ports are not allowed.")

    hostname = (parsed.hostname or "").lower()
    if not hostname:
        raise InvalidRepositoryURLError("Repository URL is missing a valid hostname.")

    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        raise InvalidRepositoryURLError("IP addresses are not allowed as repository hosts.")

    if hostname != GITHUB_HOST:
        raise InvalidRepositoryURLError(
            f"Only exact host '{GITHUB_HOST}' is allowed."
        )

    if parsed.query:
        raise InvalidRepositoryURLError("Query strings are not allowed in repository URLs.")

    if parsed.fragment:
        raise InvalidRepositoryURLError("URL fragments are not allowed in repository URLs.")


def _extract_owner_and_repo(parsed: SplitResult, raw_url: str) -> tuple[str, str]:
    """Validate URL path structure and extract GitHub owner and repository name."""
    # Reject empty query/fragment markers like trailing '?' or '#' that urlsplit strips.
    if "?" in raw_url or "#" in raw_url:
        raise InvalidRepositoryURLError(
            "Query strings and fragments are not allowed in repository URLs."
        )

    path = parsed.path
    if not path or not path.startswith("/"):
        raise InvalidRepositoryURLError("Repository URL must include /owner/repo path.")

    if "//" in path:
        raise InvalidRepositoryURLError("Repository path must not contain empty segments.")

    if ".." in path:
        raise InvalidRepositoryURLError("Path traversal sequences are not allowed.")

    trimmed_path = path[:-1] if path.endswith("/") else path
    segments = trimmed_path.lstrip("/").split("/")
    if len(segments) != 2 or any(not seg for seg in segments):
        raise InvalidRepositoryURLError(
            "Repository URL path must contain exactly '/owner/repo'."
        )

    owner, raw_repo = segments
    if not _OWNER_RE.fullmatch(owner):
        raise InvalidRepositoryURLError(f"Invalid GitHub owner name: {owner!r}.")

    repo = raw_repo[:-4] if raw_repo.lower().endswith(".git") else raw_repo
    if not repo or repo in {".", ".."} or not _REPO_RE.fullmatch(repo):
        raise InvalidRepositoryURLError(f"Invalid GitHub repository name: {raw_repo!r}.")

    return owner, repo


def validate_github_url(url: str) -> ValidatedGitHubRepo:
    """Validate and normalize a GitHub repository URL.

    Accepts only HTTPS URLs targeting ``github.com`` with an exact ``/owner/repo``
    (or ``/owner/repo.git``) path and returns a canonical ``https://github.com/owner/repo``
    URL without ``.git``.
    """
    cleaned = _sanitize_and_check_raw(url)
    parsed = urlsplit(cleaned)
    _validate_scheme_and_host(parsed)
    owner, repo = _extract_owner_and_repo(parsed, cleaned)

    canonical_url = f"https://{GITHUB_HOST}/{owner}/{repo}"
    return ValidatedGitHubRepo(
        owner=owner,
        repo=repo,
        canonical_url=canonical_url,
        original_url=url,
    )


def normalize_github_url(url: str) -> str:
    """Validate a GitHub repository URL and return its canonical HTTPS URL."""
    return validate_github_url(url).canonical_url
