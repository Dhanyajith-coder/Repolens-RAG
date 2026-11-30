"""Detect and redact common secrets in in-memory text content."""

from __future__ import annotations

from dataclasses import dataclass
import re

REDACTED = "[REDACTED]"

_LINE_BREAK_RE = re.compile(r"\r\n|\r|\n")
_PLACEHOLDER_VALUES = frozenset(
    {
        "changeme",
        "change_me",
        "change-me",
        "example",
        "example_key",
        "none",
        "null",
        "placeholder",
        "password",
        "redacted",
        "replace_me",
        "undefined",
        "your-api-key",
        "your_api_key",
        "your-password",
        "your_password",
        "your-token",
        "your_token",
    }
)


@dataclass(frozen=True, slots=True)
class SecretFinding:
    """Secret category and one-based source line; never contains secret text."""

    secret_type: str
    line_number: int


@dataclass(frozen=True, slots=True)
class SecretScanResult:
    """Sanitized text and metadata for each detected secret."""

    sanitized_content: str
    findings: list[SecretFinding]


@dataclass(frozen=True, slots=True)
class _SecretSpan:
    start: int
    end: int
    secret_type: str
    priority: int


_DIRECT_PATTERNS: tuple[tuple[str, re.Pattern[str], int], ...] = (
    (
        "private_key",
        re.compile(
            r"-----BEGIN (?P<label>(?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY)"
            r"-----[\s\S]*?-----END (?P=label)-----"
        ),
        100,
    ),
    (
        "database_connection_string",
        re.compile(
            r"(?i)\b(?:jdbc:)?(?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|"
            r"redis|rediss|amqps?|sqlserver)://"
            r"(?P<secret>[^:/?#@\s]+:[^/?#@\s]+)@"
        ),
        90,
    ),
    (
        "github_token",
        re.compile(
            r"(?<![A-Za-z0-9_])(?:github_pat_[A-Za-z0-9_]{20,}|"
            r"gh[pousr]_[A-Za-z0-9]{20,})(?![A-Za-z0-9_])"
        ),
        80,
    ),
    (
        "token",
        re.compile(
            r"(?<![A-Za-z0-9])(?:"
            r"(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{12,}|"
            r"xox[baprs]-[A-Za-z0-9-]{10,}|"
            r"glpat-[A-Za-z0-9_-]{20,}|"
            r"npm_[A-Za-z0-9]{20,}|"
            r"AIza[0-9A-Za-z_-]{30,}|"
            r"AKIA[0-9A-Z]{16}|"
            r"eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
            r")(?![A-Za-z0-9_])"
        ),
        70,
    ),
    (
        "token",
        re.compile(
            r"(?i)\bBearer\s+(?P<secret>[A-Za-z0-9._~+/-]{16,}={0,2})"
        ),
        70,
    ),
)

_ASSIGNMENT_VALUE_RE = r"""
    (?<![A-Za-z0-9_])
    ["']?(?:{keys})(?![A-Za-z0-9_])["']?\s*[:=]\s*
    (?:
        "(?P<double>[^"\r\n]+)"
        | '(?P<single>[^'\r\n]+)'
        | (?P<bare>[^\s,;#}}\]]+)
    )
"""

_ASSIGNMENT_PATTERNS: tuple[tuple[str, re.Pattern[str], int], ...] = (
    (
        "password",
        re.compile(
            _ASSIGNMENT_VALUE_RE.format(keys=r"password|passwd|pwd"),
            re.IGNORECASE | re.VERBOSE,
        ),
        40,
    ),
    (
        "api_key",
        re.compile(
            _ASSIGNMENT_VALUE_RE.format(
                keys=(
                    r"api[_-]?(?:key|secret)|client[_-]?secret|secret[_-]?key"
                )
            ),
            re.IGNORECASE | re.VERBOSE,
        ),
        30,
    ),
    (
        "token",
        re.compile(
            _ASSIGNMENT_VALUE_RE.format(
                keys=(
                    r"access[_-]?token|auth[_-]?token|refresh[_-]?token|"
                    r"bearer[_-]?token|token"
                )
            ),
            re.IGNORECASE | re.VERBOSE,
        ),
        20,
    ),
)

_ENV_REFERENCE_RE = re.compile(
    r"(?:\$\{[^}]+\}|\$[A-Za-z_][A-Za-z0-9_]*|"
    r"(?:os\.getenv|os\.environ\.get|getenv)\s*\([^)]*\)|"
    r"(?:os\.environ|process\.env)\.[A-Za-z_][A-Za-z0-9_]*|"
    r"[A-Za-z_][A-Za-z0-9_.]*\s*\([^)]*\))",
    re.IGNORECASE,
)


def _assignment_secret_span(
    match: re.Match[str],
) -> tuple[int, int, str] | None:
    for group_name in ("double", "single", "bare"):
        value = match.group(group_name)
        if value is not None:
            normalized_value = value.strip().casefold()
            if (
                not normalized_value
                or normalized_value in _PLACEHOLDER_VALUES
                or _ENV_REFERENCE_RE.fullmatch(value.strip()) is not None
            ):
                return None
            return match.start(group_name), match.end(group_name), value
    return None


def _is_database_connection_string(
    content: str,
    start: int,
    end: int,
) -> bool:
    line_start = max(content.rfind("\n", 0, start), content.rfind("\r", 0, start)) + 1
    line_ends = [
        position
        for position in (content.find("\n", end), content.find("\r", end))
        if position >= 0
    ]
    line_end = min(line_ends) if line_ends else len(content)
    return (
        re.search(
            r"(?i)\b(?:server|host|data\s+source)\s*=",
            content[line_start:line_end],
        )
        is not None
    )


def _collect_secret_spans(content: str) -> list[_SecretSpan]:
    spans: list[_SecretSpan] = []
    for secret_type, pattern, priority in _DIRECT_PATTERNS:
        for match in pattern.finditer(content):
            group_name = "secret" if "secret" in pattern.groupindex else 0
            spans.append(
                _SecretSpan(
                    start=match.start(group_name),
                    end=match.end(group_name),
                    secret_type=secret_type,
                    priority=priority,
                )
            )

    for secret_type, pattern, priority in _ASSIGNMENT_PATTERNS:
        for match in pattern.finditer(content):
            span = _assignment_secret_span(match)
            if span is not None:
                start, end, _ = span
                candidate_type = secret_type
                candidate_priority = priority
                if secret_type == "password" and _is_database_connection_string(
                    content,
                    start,
                    end,
                ):
                    candidate_type = "database_connection_string"
                    candidate_priority = 90
                spans.append(
                    _SecretSpan(
                        start=start,
                        end=end,
                        secret_type=candidate_type,
                        priority=candidate_priority,
                    )
                )

    spans.sort(key=lambda span: (-span.priority, span.start, -(span.end - span.start)))
    selected: list[_SecretSpan] = []
    for span in spans:
        if any(
            span.start < existing.end and existing.start < span.end
            for existing in selected
        ):
            continue
        selected.append(span)
    selected.sort(key=lambda span: span.start)
    return selected


def _line_number(content: str, position: int) -> int:
    return len(_LINE_BREAK_RE.findall(content, 0, position)) + 1


def _redacted_value(value: str) -> str:
    return REDACTED + "".join(_LINE_BREAK_RE.findall(value))


def scan_and_redact_secrets(content: str) -> SecretScanResult:
    """Return sanitized text and secret types with their original line numbers."""
    if not isinstance(content, str):
        raise TypeError("content must be a string.")

    spans = _collect_secret_spans(content)
    sanitized_content = content
    for span in reversed(spans):
        sanitized_content = (
            sanitized_content[: span.start]
            + _redacted_value(content[span.start : span.end])
            + sanitized_content[span.end :]
        )

    findings = [
        SecretFinding(
            secret_type=span.secret_type,
            line_number=_line_number(content, span.start),
        )
        for span in spans
    ]
    return SecretScanResult(
        sanitized_content=sanitized_content,
        findings=findings,
    )
