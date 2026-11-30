"""Unit tests for SQLite job creation and status repository functions."""

from datetime import datetime, timezone
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid

from storage import database
from storage.job_repository import (
    JobNotFoundError,
    VALID_JOB_STATUSES,
    create_job,
    get_job,
    get_jobs_by_repository,
    update_job_status,
)


class TestJobRepository(unittest.TestCase):
    """CRUD and validation tests for storage.job_repository."""

    def setUp(self) -> None:
        self._temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._temp_dir.name) / "test_repolens.db"
        self._db_patch = patch.object(database, "DB_PATH", self.db_path)
        self._db_patch.start()

    def tearDown(self) -> None:
        self._db_patch.stop()
        self._temp_dir.cleanup()

    def test_create_job_sets_expected_defaults(self) -> None:
        job = create_job("https://github.com/octocat/Hello-World", "main")

        parsed_uuid = uuid.UUID(job["job_id"])
        self.assertEqual(str(parsed_uuid), job["job_id"])
        self.assertEqual(job["repository"], "https://github.com/octocat/Hello-World")
        self.assertEqual(job["requested_ref"], "main")
        self.assertIsNone(job["commit_sha"])
        self.assertEqual(job["status"], "queued")
        self.assertIsNone(job["error_message"])

        created_dt = datetime.fromisoformat(job["created_at"])  # type: ignore[arg-type]
        updated_dt = datetime.fromisoformat(job["updated_at"])  # type: ignore[arg-type]
        self.assertEqual(created_dt.tzinfo, timezone.utc)
        self.assertEqual(updated_dt.tzinfo, timezone.utc)
        self.assertEqual(job["created_at"], job["updated_at"])

    def test_create_job_generates_unique_ids_and_validates_inputs(self) -> None:
        first = create_job("https://github.com/octocat/Hello-World", "main")
        second = create_job("https://github.com/octocat/Hello-World", "main")
        self.assertNotEqual(first["job_id"], second["job_id"])

        for bad_repo, bad_ref in [("", "main"), ("   ", "main"), ("owner/repo", ""), ("owner/repo", "  ")]:
            with self.subTest(bad_repo=bad_repo, bad_ref=bad_ref):
                with self.assertRaises(ValueError):
                    create_job(bad_repo, bad_ref)

    def test_get_job_returns_existing_and_none_for_missing(self) -> None:
        created = create_job("https://github.com/octocat/Spoon-Knife", "develop")

        fetched = get_job(created["job_id"])  # type: ignore[arg-type]
        self.assertEqual(fetched, created)

        self.assertIsNone(get_job("00000000-0000-0000-0000-000000000000"))
        self.assertIsNone(get_job(""))

    def test_update_job_status_updates_status_timestamp_and_error_message(self) -> None:
        created = create_job("https://github.com/octocat/Hello-World", "main")
        job_id = created["job_id"]
        assert job_id is not None

        time.sleep(0.002)
        running = update_job_status(job_id, "running")
        self.assertEqual(running["status"], "running")
        self.assertIsNone(running["error_message"])
        self.assertGreater(running["updated_at"], created["updated_at"])  # type: ignore[operator]
        self.assertEqual(running["created_at"], created["created_at"])

        time.sleep(0.002)
        failed = update_job_status(job_id, "failed", error_message="Clone timed out")
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["error_message"], "Clone timed out")
        self.assertGreater(failed["updated_at"], running["updated_at"])  # type: ignore[operator]

        completed = update_job_status(job_id, "completed")
        self.assertEqual(completed["status"], "completed")
        self.assertIsNone(completed["error_message"])
        self.assertEqual(get_job(job_id), completed)

    def test_update_job_status_rejects_invalid_status_and_missing_job(self) -> None:
        created = create_job("https://github.com/octocat/Hello-World", "main")
        job_id = created["job_id"]
        assert job_id is not None

        for invalid_status in ("pending", "cancelled", "COMPLETED", "", "unknown"):
            with self.subTest(invalid_status=invalid_status):
                self.assertNotIn(invalid_status, VALID_JOB_STATUSES)
                with self.assertRaises(ValueError):
                    update_job_status(job_id, invalid_status)

        self.assertEqual(get_job(job_id), created)

        with self.assertRaises(JobNotFoundError):
            update_job_status("00000000-0000-0000-0000-000000000000", "running")

    def test_get_jobs_by_repository_filters_and_preserves_order(self) -> None:
        repo_a = "https://github.com/octocat/Hello-World"
        repo_b = "https://github.com/octocat/Spoon-Knife"

        job_a1 = create_job(repo_a, "main")
        job_b1 = create_job(repo_b, "main")
        job_a2 = create_job(repo_a, "v1.0.0")

        jobs_a = get_jobs_by_repository(repo_a)
        self.assertEqual(jobs_a, [job_a1, job_a2])
        self.assertEqual(get_jobs_by_repository(repo_b), [job_b1])
        self.assertEqual(get_jobs_by_repository("https://github.com/octocat/Missing"), [])
        self.assertEqual(get_jobs_by_repository("' OR '1'='1"), [])


if __name__ == "__main__":
    unittest.main()
