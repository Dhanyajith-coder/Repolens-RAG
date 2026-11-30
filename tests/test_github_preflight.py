"""Offline unit tests for unauthenticated GitHub API pre-flight checks."""

import unittest
from unittest.mock import patch

import httpx

from ingestion.github_preflight import _parse_optional_int
from ingestion import (
    GitHubNetworkError,
    GitHubPreflightError,
    GitHubRateLimitError,
    GitHubRepoPreflightResult,
    GitHubServerError,
    InvalidRepositoryURLError,
    RateLimitInfo,
    RepositoryNotFoundOrPrivateError,
    ValidatedGitHubRepo,
    check_github_repository,
    validate_github_url,
)


def _make_repo(
    url: str = "https://github.com/Dhanyajith-coder/Repolens-RAG",
) -> ValidatedGitHubRepo:
    return validate_github_url(url)


def _make_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


class TestGitHubPreflightSuccess(unittest.TestCase):
    """Positive pre-flight response parsing and lifecycle tests."""

    def test_valid_public_repository_response(self) -> None:
        captured_requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured_requests.append(request)
            return httpx.Response(
                200,
                headers={
                    "X-RateLimit-Limit": "60",
                    "X-RateLimit-Remaining": "59",
                    "X-RateLimit-Used": "1",
                    "X-RateLimit-Reset": "1796000000",
                    "X-RateLimit-Resource": "core",
                },
                json={
                    "full_name": "Dhanyajith-coder/Repolens-RAG",
                    "private": False,
                    "visibility": "public",
                    "size": 1420,
                    "clone_url": "https://evil.example.com/should-not-be-followed.git",
                },
            )

        repo = _make_repo("https://github.com/Dhanyajith-coder/Repolens-RAG.git")
        with _make_client(handler) as client:
            result = check_github_repository(repo, client=client)

        self.assertIsInstance(result, GitHubRepoPreflightResult)
        self.assertEqual(len(captured_requests), 1)
        req = captured_requests[0]
        self.assertEqual(req.method, "GET")
        self.assertEqual(
            str(req.url),
            "https://api.github.com/repos/Dhanyajith-coder/Repolens-RAG",
        )
        self.assertNotIn("authorization", {k.lower() for k in req.headers.keys()})

        self.assertEqual(
            result.api_url,
            "https://api.github.com/repos/Dhanyajith-coder/Repolens-RAG",
        )
        self.assertTrue(result.exists)
        self.assertTrue(result.is_public)
        self.assertEqual(result.visibility, "public")
        self.assertEqual(result.size_kb, 1420)
        self.assertEqual(
            result.rate_limit,
            RateLimitInfo(
                limit=60,
                remaining=59,
                used=1,
                reset_timestamp=1796000000,
                resource="core",
                retry_after_seconds=None,
            ),
        )

    def test_zero_size_repo_and_missing_visibility_or_rate_limit_headers(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                headers={"X-RateLimit-Remaining": "not-an-int"},
                json={"private": False, "size": 0},
            )

        with _make_client(handler) as client:
            result = check_github_repository(_make_repo(), client=client)

        self.assertTrue(result.exists)
        self.assertTrue(result.is_public)
        self.assertEqual(result.visibility, "public")
        self.assertEqual(result.size_kb, 0)
        self.assertIsNone(result.rate_limit.limit)
        self.assertIsNone(result.rate_limit.remaining)

    def test_malformed_and_unicode_rate_limit_headers_return_none(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                headers=httpx.Headers(
                    [
                        (b"x-ratelimit-limit", b"\xb2"),
                        (b"x-ratelimit-remaining", b"-1"),
                        (b"x-ratelimit-used", b"12.5"),
                        (b"x-ratelimit-reset", b"   "),
                        (b"retry-after", b"abc"),
                    ]
                ),
                json={"private": False, "visibility": "public", "size": 42},
            )

        with _make_client(handler) as client:
            result = check_github_repository(_make_repo(), client=client)

        self.assertEqual(
            result.rate_limit,
            RateLimitInfo(
                limit=None,
                remaining=None,
                used=None,
                reset_timestamp=None,
                resource=None,
                retry_after_seconds=None,
            ),
        )
        self.assertIsNone(_parse_optional_int("\u00b2"))
        self.assertIsNone(_parse_optional_int("\u0663"))

    def test_owned_client_lifecycle_closes_when_client_not_provided(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"private": False, "visibility": "public", "size": 5})

        owned_client = httpx.Client(
            transport=httpx.MockTransport(handler),
            follow_redirects=False,
        )
        with patch("ingestion.github_preflight.httpx.Client", return_value=owned_client) as mock_cls:
            result = check_github_repository(_make_repo(), timeout=7.5)

        mock_cls.assert_called_once_with(timeout=7.5, follow_redirects=False)
        self.assertTrue(owned_client.is_closed)
        self.assertEqual(result.size_kb, 5)

    def test_caller_supplied_client_remains_open(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"private": False, "visibility": "public", "size": 10})

        client = _make_client(handler)
        try:
            check_github_repository(_make_repo(), client=client)
            self.assertFalse(client.is_closed)
        finally:
            client.close()


class TestGitHubPreflightErrorsAndSecurity(unittest.TestCase):
    """Negative, rate-limit, error-handling, and SSRF protection test cases."""

    def test_404_raises_not_found_or_private_with_rate_limit(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(
                404,
                headers={"X-RateLimit-Limit": "60", "X-RateLimit-Remaining": "58"},
                json={"message": "Not Found"},
            )

        with _make_client(handler) as client:
            with self.assertRaises(RepositoryNotFoundOrPrivateError) as ctx:
                check_github_repository(_make_repo(), client=client)

        self.assertEqual(ctx.exception.status_code, 404)
        self.assertIsNotNone(ctx.exception.rate_limit)
        self.assertEqual(ctx.exception.rate_limit.remaining, 58)
        self.assertIn("private", str(ctx.exception).lower())

    def test_defensive_rejection_when_200_reports_private_or_non_public(self) -> None:
        for payload in [
            {"private": True, "visibility": "private", "size": 10},
            {"private": False, "visibility": "private", "size": 10},
            {"private": False, "visibility": "internal", "size": 10},
        ]:
            with self.subTest(payload=payload):
                def handler(_: httpx.Request, body=payload) -> httpx.Response:
                    return httpx.Response(200, json=body)

                with _make_client(handler) as client:
                    with self.assertRaises(RepositoryNotFoundOrPrivateError):
                        check_github_repository(_make_repo(), client=client)

    def test_403_primary_rate_limit_raises_rate_limit_error(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(
                403,
                headers={
                    "X-RateLimit-Limit": "60",
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Used": "60",
                    "X-RateLimit-Reset": "1796003600",
                },
                json={"message": "API rate limit exceeded"},
            )

        with _make_client(handler) as client:
            with self.assertRaises(GitHubRateLimitError) as ctx:
                check_github_repository(_make_repo(), client=client)

        self.assertEqual(ctx.exception.status_code, 403)
        self.assertEqual(ctx.exception.rate_limit.remaining, 0)
        self.assertEqual(ctx.exception.rate_limit.reset_timestamp, 1796003600)

    def test_403_secondary_rate_limit_and_429_raise_rate_limit_error(self) -> None:
        cases = [
            (
                403,
                {"Retry-After": "120", "X-RateLimit-Remaining": "50"},
                {"message": "You have exceeded a secondary rate limit."},
            ),
            (
                403,
                {"X-RateLimit-Remaining": "50"},
                {"message": "Secondary rate limit hit"},
            ),
            (
                429,
                {"Retry-After": "30"},
                {"message": "Too Many Requests"},
            ),
        ]
        for status, headers, body in cases:
            with self.subTest(status=status, headers=headers, body=body):
                def handler(_: httpx.Request, s=status, h=headers, b=body) -> httpx.Response:
                    return httpx.Response(s, headers=h, json=b)

                with _make_client(handler) as client:
                    with self.assertRaises(GitHubRateLimitError) as ctx:
                        check_github_repository(_make_repo(), client=client)
                self.assertEqual(ctx.exception.status_code, status)

    def test_403_without_rate_limit_raises_preflight_error(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(
                403,
                headers={"X-RateLimit-Limit": "60", "X-RateLimit-Remaining": "55"},
                json={"message": "Repository access blocked"},
            )

        with _make_client(handler) as client:
            with self.assertRaises(GitHubPreflightError) as ctx:
                check_github_repository(_make_repo(), client=client)

        self.assertNotIsInstance(ctx.exception, GitHubRateLimitError)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_5xx_server_errors_raise_server_error(self) -> None:
        for status in (500, 502, 503, 504):
            with self.subTest(status=status):
                def handler(_: httpx.Request, code=status) -> httpx.Response:
                    return httpx.Response(code, json={"message": "Server Error"})

                with _make_client(handler) as client:
                    with self.assertRaises(GitHubServerError) as ctx:
                        check_github_repository(_make_repo(), client=client)
                self.assertEqual(ctx.exception.status_code, status)

    def test_redirects_are_never_followed(self) -> None:
        calls = 0

        def handler(_: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(
                302,
                headers={"Location": "http://169.254.169.254/latest/meta-data"},
            )

        with httpx.Client(
            transport=httpx.MockTransport(handler),
            follow_redirects=True,
        ) as permissive_client:
            with self.assertRaises(GitHubPreflightError) as ctx:
                check_github_repository(_make_repo(), client=permissive_client)

        self.assertEqual(calls, 1)
        self.assertEqual(ctx.exception.status_code, 302)

    def test_rejects_unvalidated_or_spoofed_repo_before_http_call(self) -> None:
        called = False

        def handler(_: httpx.Request) -> httpx.Response:
            nonlocal called
            called = True
            return httpx.Response(200, json={"private": False, "size": 1})

        spoofed_cases: list[object] = [
            "https://github.com/owner/repo",
            ValidatedGitHubRepo(
                owner="../evil",
                repo="repo",
                canonical_url="https://github.com/owner/repo",
                original_url="https://github.com/owner/repo",
            ),
            ValidatedGitHubRepo(
                owner="owner",
                repo="repo",
                canonical_url="https://127.0.0.1/owner/repo",
                original_url="https://127.0.0.1/owner/repo",
            ),
        ]
        with _make_client(handler) as client:
            for bad_repo in spoofed_cases:
                with self.subTest(bad_repo=bad_repo):
                    with self.assertRaises(InvalidRepositoryURLError):
                        check_github_repository(bad_repo, client=client)  # type: ignore[arg-type]

        self.assertFalse(called)

    def test_invalid_payloads_and_invalid_size_values(self) -> None:
        bad_bodies: list[object] = [
            ["not-a-dict"],
            {"size": 10},
            {"private": "false", "size": 10},
            {"private": False, "visibility": 123, "size": 10},
            {"private": False},
            {"private": False, "size": -1},
            {"private": False, "size": True},
            {"private": False, "size": 12.5},
            {"private": False, "size": "100"},
        ]
        for body in bad_bodies:
            with self.subTest(body=body):
                def handler(_: httpx.Request, payload=body) -> httpx.Response:
                    return httpx.Response(200, json=payload)

                with _make_client(handler) as client:
                    with self.assertRaises(GitHubPreflightError):
                        check_github_repository(_make_repo(), client=client)

    def test_invalid_json_body_raises_preflight_error(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b"not-json")

        with _make_client(handler) as client:
            with self.assertRaises(GitHubPreflightError):
                check_github_repository(_make_repo(), client=client)

    def test_timeout_and_network_errors_raise_network_error(self) -> None:
        def raise_timeout(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out", request=request)

        def raise_connect_error(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection failed", request=request)

        for handler in (raise_timeout, raise_connect_error):
            with self.subTest(handler=handler.__name__):
                with _make_client(handler) as client:
                    with self.assertRaises(GitHubNetworkError):
                        check_github_repository(_make_repo(), client=client)

    def test_invalid_timeout_value_raises_value_error(self) -> None:
        for bad_timeout in (
            0,
            0.0,
            -1.0,
            float("nan"),
            float("inf"),
            float("-inf"),
            True,
        ):
            with self.subTest(bad_timeout=bad_timeout):
                with self.assertRaises(ValueError):
                    check_github_repository(_make_repo(), timeout=bad_timeout)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
