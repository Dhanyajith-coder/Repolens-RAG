"""Offline unit tests for GitHub branch, tag, and commit resolution."""

import unittest

import httpx

from ingestion.commit_resolver import (
    CommitNotFoundError,
    CommitResolutionNetworkError,
    CommitResolutionRateLimitError,
    CommitResolutionTimeoutError,
    InvalidGitReferenceError,
    MalformedCommitResponseError,
    resolve_commit_sha,
)
from ingestion.url_validator import ValidatedGitHubRepo, validate_github_url


def _make_repo() -> ValidatedGitHubRepo:
    return validate_github_url("https://github.com/octocat/Hello-World")


def _make_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


class TestCommitResolverSuccess(unittest.TestCase):
    """Successful reference lookup and endpoint construction tests."""

    def test_resolves_branch_tag_full_sha_and_short_sha(self) -> None:
        full_sha = "a" * 40
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(200, json={"sha": full_sha})

        references = (
            "main",
            "release-2.0",
            full_sha,
            "abc1234",
        )
        with _make_client(handler) as client:
            results = [
                resolve_commit_sha(_make_repo(), reference, client=client)
                for reference in references
            ]

        self.assertEqual(results, [full_sha] * len(references))
        self.assertEqual(len(requests), len(references))
        self.assertEqual(
            [request.url.path for request in requests],
            [
                f"/repos/octocat/Hello-World/commits/{reference}"
                for reference in references
            ],
        )

    def test_encodes_slashes_in_branch_names_as_one_ref_segment(self) -> None:
        full_sha = "b" * 40
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(200, json={"sha": full_sha})

        with _make_client(handler) as client:
            result = resolve_commit_sha(_make_repo(), "feature/api-v2", client=client)

        self.assertEqual(result, full_sha)
        self.assertEqual(
            requests[0].url.raw_path,
            b"/repos/octocat/Hello-World/commits/feature%2Fapi-v2",
        )

    def test_uses_existing_http_headers_and_disables_redirects(self) -> None:
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(200, json={"sha": "c" * 40})

        with _make_client(handler) as client:
            resolve_commit_sha(_make_repo(), "main", timeout=4.5, client=client)

        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0].method, "GET")
        self.assertEqual(
            str(requests[0].url),
            "https://api.github.com/repos/octocat/Hello-World/commits/main",
        )
        self.assertEqual(requests[0].headers["Accept"], "application/vnd.github+json")


class TestCommitResolverFailures(unittest.TestCase):
    """Invalid references and GitHub API failure handling tests."""

    def test_rejects_invalid_references_before_request(self) -> None:
        calls = 0

        def handler(_: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(200, json={"sha": "d" * 40})

        invalid_references: list[object] = [
            "",
            " ",
            "../main",
            "/main",
            "main/",
            "feature//main",
            "main..next",
            "main?tab=1",
            "main.lock",
            None,
        ]
        with _make_client(handler) as client:
            for reference in invalid_references:
                with self.subTest(reference=reference):
                    with self.assertRaises(InvalidGitReferenceError):
                        resolve_commit_sha(  # type: ignore[arg-type]
                            _make_repo(),
                            reference,  # type: ignore[arg-type]
                            client=client,
                        )

        self.assertEqual(calls, 0)

    def test_404_raises_commit_not_found(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(404, json={"message": "Not Found"})

        with _make_client(handler) as client:
            with self.assertRaises(CommitNotFoundError) as context:
                resolve_commit_sha(_make_repo(), "missing-branch", client=client)

        self.assertEqual(context.exception.status_code, 404)

    def test_rate_limit_responses_raise_resolution_error(self) -> None:
        cases = (
            (403, {"X-RateLimit-Remaining": "0"}),
            (429, {"Retry-After": "30"}),
        )
        for status, headers in cases:
            with self.subTest(status=status):
                def handler(_: httpx.Request, code=status, response_headers=headers) -> httpx.Response:
                    return httpx.Response(
                        code,
                        headers=response_headers,
                        json={"message": "API rate limit exceeded"},
                    )

                with _make_client(handler) as client:
                    with self.assertRaises(CommitResolutionRateLimitError) as context:
                        resolve_commit_sha(_make_repo(), "main", client=client)

                self.assertEqual(context.exception.status_code, status)

    def test_network_errors_and_timeouts_are_distinguished(self) -> None:
        def raise_network_error(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection failed", request=request)

        def raise_timeout(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("request timed out", request=request)

        with _make_client(raise_network_error) as client:
            with self.assertRaises(CommitResolutionNetworkError):
                resolve_commit_sha(_make_repo(), "main", client=client)

        with _make_client(raise_timeout) as client:
            with self.assertRaises(CommitResolutionTimeoutError):
                resolve_commit_sha(_make_repo(), "main", client=client)

    def test_malformed_json_payloads_and_shas_raise_errors(self) -> None:
        responses = (
            httpx.Response(200, content=b"not-json"),
            httpx.Response(200, json=["not", "an", "object"]),
            httpx.Response(200, json={}),
            httpx.Response(200, json={"sha": "a" * 39}),
            httpx.Response(200, json={"sha": "g" * 40}),
            httpx.Response(200, json={"sha": 123}),
        )
        for response in responses:
            with self.subTest(response=response):
                def handler(_: httpx.Request, result=response) -> httpx.Response:
                    return result

                with _make_client(handler) as client:
                    with self.assertRaises(MalformedCommitResponseError):
                        resolve_commit_sha(_make_repo(), "main", client=client)

    def test_github_422_and_invalid_timeout_raise_custom_errors(self) -> None:
        calls = 0

        def handler(_: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(422, json={"message": "Invalid commit reference"})

        with _make_client(handler) as client:
            with self.assertRaises(InvalidGitReferenceError):
                resolve_commit_sha(_make_repo(), "main", client=client)

        self.assertEqual(calls, 1)
        with self.assertRaises(ValueError):
            resolve_commit_sha(_make_repo(), "main", timeout=0)


if __name__ == "__main__":
    unittest.main()
