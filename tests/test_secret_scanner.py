"""Tests for detecting and redacting secrets in text."""

import unittest

from ingestion.secret_scanner import scan_and_redact_secrets


class TestSecretScanner(unittest.TestCase):
    def test_detects_and_redacts_github_personal_access_tokens(self) -> None:
        secret = "ghp_" + "a" * 36

        result = scan_and_redact_secrets(f"GITHUB_TOKEN={secret}")

        self.assertIn("[REDACTED]", result.sanitized_content)
        self.assertNotIn(secret, result.sanitized_content)
        self.assertEqual(
            [(finding.secret_type, finding.line_number) for finding in result.findings],
            [("github_token", 1)],
        )

    def test_detects_api_key_assignments_and_common_token_formats(self) -> None:
        api_key = "private-api-key-value-123"
        stripe_key = "sk_live_" + "a" * 24
        content = f'api_key = "{api_key}"\nstripe = "{stripe_key}"'

        result = scan_and_redact_secrets(content)

        self.assertNotIn(api_key, result.sanitized_content)
        self.assertNotIn(stripe_key, result.sanitized_content)
        self.assertEqual(
            [(finding.secret_type, finding.line_number) for finding in result.findings],
            [("api_key", 1), ("token", 2)],
        )

    def test_detects_password_assignments(self) -> None:
        secret = "correct-horse-battery-staple"

        result = scan_and_redact_secrets(f'password = "{secret}"')

        self.assertNotIn(secret, result.sanitized_content)
        self.assertEqual(
            [(finding.secret_type, finding.line_number) for finding in result.findings],
            [("password", 1)],
        )

    def test_exact_assignment_keys_remain_detectable(self) -> None:
        content = (
            'api_key = "api-key-secret"\n'
            'password = "password-secret"\n'
            'token = "token-secret-value"'
        )

        result = scan_and_redact_secrets(content)

        self.assertEqual(
            [(finding.secret_type, finding.line_number) for finding in result.findings],
            [("api_key", 1), ("password", 2), ("token", 3)],
        )
        self.assertNotIn("api-key-secret", result.sanitized_content)
        self.assertNotIn("password-secret", result.sanitized_content)
        self.assertNotIn("token-secret-value", result.sanitized_content)

    def test_does_not_match_secret_keys_inside_longer_identifiers(self) -> None:
        content = (
            'my_api_key = "ordinary-value"\n'
            'password_hash = "ordinary-value"\n'
            'tokenized_data = "ordinary-value"'
        )

        result = scan_and_redact_secrets(content)

        self.assertEqual(result.sanitized_content, content)
        self.assertEqual(result.findings, [])

    def test_detects_database_connection_strings_with_credentials(self) -> None:
        connection_string = "postgresql://dbuser:db-password@localhost:5432/app"

        result = scan_and_redact_secrets(f"DATABASE_URL={connection_string}")

        self.assertNotIn("dbuser", result.sanitized_content)
        self.assertNotIn("db-password", result.sanitized_content)
        self.assertEqual(
            [(finding.secret_type, finding.line_number) for finding in result.findings],
            [("database_connection_string", 1)],
        )

        odbc_password = "odbc-database-password"
        odbc_connection = (
            f"Server=localhost;Database=app;User Id=dbuser;Password={odbc_password};"
        )
        odbc_result = scan_and_redact_secrets(odbc_connection)

        self.assertNotIn(odbc_password, odbc_result.sanitized_content)
        self.assertEqual(
            [
                (finding.secret_type, finding.line_number)
                for finding in odbc_result.findings
            ],
            [("database_connection_string", 1)],
        )

    def test_detects_and_redacts_pem_private_key_blocks(self) -> None:
        private_key = (
            "-----BEGIN RSA PRIVATE KEY-----\n"
            "private-key-material\n"
            "-----END RSA PRIVATE KEY-----"
        )

        result = scan_and_redact_secrets(f"header\n{private_key}\nfooter")

        self.assertNotIn("private-key-material", result.sanitized_content)
        self.assertEqual(
            [(finding.secret_type, finding.line_number) for finding in result.findings],
            [("private_key", 2)],
        )
        self.assertEqual(
            result.sanitized_content.count("\n"),
            f"header\n{private_key}\nfooter".count("\n"),
        )

    def test_reports_multiple_secrets_on_their_original_lines(self) -> None:
        first_secret = "first-password-secret"
        second_secret = "second-api-key-secret"
        content = (
            f"password: {first_secret}\r\n"
            "ordinary text\r\n"
            f"api_key: {second_secret}\r\n"
        )

        result = scan_and_redact_secrets(content)

        self.assertEqual(
            [(finding.secret_type, finding.line_number) for finding in result.findings],
            [("password", 1), ("api_key", 3)],
        )
        self.assertEqual(result.sanitized_content.count("\r\n"), 3)

    def test_does_not_report_placeholders_or_environment_references(self) -> None:
        content = (
            'api_key = "your_api_key"\n'
            "password = get_password()\n"
            'token = "${ACCESS_TOKEN}"\n'
        )

        result = scan_and_redact_secrets(content)

        self.assertEqual(result.sanitized_content, content)
        self.assertEqual(result.findings, [])

    def test_returns_unchanged_content_when_no_secrets_are_present(self) -> None:
        content = "def greet(name):\n    return f'Hello, {name}'\n"

        result = scan_and_redact_secrets(content)

        self.assertEqual(result.sanitized_content, content)
        self.assertEqual(result.findings, [])

    def test_handles_empty_content(self) -> None:
        result = scan_and_redact_secrets("")

        self.assertEqual(result.sanitized_content, "")
        self.assertEqual(result.findings, [])

    def test_preserves_unrelated_text_and_line_breaks(self) -> None:
        secret = "unrelated-secret-value"
        content = f"keep this text\napi_key={secret}\nkeep this too\n"

        result = scan_and_redact_secrets(content)

        self.assertEqual(
            result.sanitized_content,
            "keep this text\napi_key=[REDACTED]\nkeep this too\n",
        )

    def test_original_secret_values_do_not_appear_in_findings(self) -> None:
        secret = "metadata-must-not-leak-this-value"

        result = scan_and_redact_secrets(f"password={secret}")

        self.assertNotIn(secret, result.sanitized_content)
        self.assertNotIn(secret, repr(result.findings))


if __name__ == "__main__":
    unittest.main()
