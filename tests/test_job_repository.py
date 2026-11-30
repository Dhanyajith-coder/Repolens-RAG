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
    get_active_job,
    get_job,
    get_jobs_by_repository,
    set_job_commit_sha,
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

    def test_get_active_job_matches_queued_and_running_jobs(self) -> None:
        repository = "https://github.com/octocat/Hello-World"
        queued = create_job(repository, "main")
        queued = set_job_commit_sha(queued["job_id"], "abc123")  # type: ignore[arg-type]

        self.assertEqual(get_active_job(repository, "abc123"), queued)

        running = update_job_status(queued["job_id"], "running")  # type: ignore[arg-type]
        self.assertEqual(get_active_job(repository, "abc123"), running)

    def test_get_active_job_filters_by_repository_and_commit_sha(self) -> None:
        repository = "https://github.com/octocat/Hello-World"
        other_repository = "https://github.com/octocat/Spoon-Knife"
        matching = create_job(repository, "main")
        matching = set_job_commit_sha(matching["job_id"], "abc123")  # type: ignore[arg-type]

        other_repo = create_job(other_repository, "main")
        set_job_commit_sha(other_repo["job_id"], "abc123")  # type: ignore[arg-type]
        other_commit = create_job(repository, "main")
        other_commit = set_job_commit_sha(other_commit["job_id"], "def456")  # type: ignore[arg-type]

        self.assertEqual(get_active_job(repository, "abc123"), matching)
        self.assertEqual(get_active_job(repository, "def456"), other_commit)
        self.assertIsNone(get_active_job(other_repository, "def456"))
        self.assertIsNone(get_active_job(repository, "missing-sha"))

    def test_get_active_job_returns_most_recently_updated_match(self) -> None:
        repository = "https://github.com/octocat/Hello-World"
        first = create_job(repository, "main")
        set_job_commit_sha(first["job_id"], "abc123")  # type: ignore[arg-type]
        second = create_job(repository, "main")
        set_job_commit_sha(second["job_id"], "abc123")  # type: ignore[arg-type]
        time.sleep(0.002)
        first = update_job_status(first["job_id"], "running")  # type: ignore[arg-type]

        self.assertEqual(get_active_job(repository, "abc123"), first)

    def test_get_active_job_excludes_completed_and_failed_jobs(self) -> None:
        repository = "https://github.com/octocat/Hello-World"
        completed = create_job(repository, "main")
        set_job_commit_sha(completed["job_id"], "completed-sha")  # type: ignore[arg-type]
        update_job_status(completed["job_id"], "completed")  # type: ignore[arg-type]

        failed = create_job(repository, "main")
        set_job_commit_sha(failed["job_id"], "failed-sha")  # type: ignore[arg-type]
        update_job_status(failed["job_id"], "failed")  # type: ignore[arg-type]

        self.assertIsNone(get_active_job(repository, "completed-sha"))
        self.assertIsNone(get_active_job(repository, "failed-sha"))
        self.assertIsNone(get_active_job(repository, "missing-sha"))

    def test_set_job_commit_sha_updates_correct_job_and_timestamp(self) -> None:
        first = create_job("https://github.com/octocat/Hello-World", "main")
        second = create_job("https://github.com/octocat/Spoon-Knife", "main")
        time.sleep(0.002)

        updated = set_job_commit_sha(first["job_id"], "abc123")  # type: ignore[arg-type]

        self.assertEqual(updated["commit_sha"], "abc123")
        self.assertGreater(updated["updated_at"], first["updated_at"])  # type: ignore[operator]
        self.assertEqual(get_job(first["job_id"]), updated)  # type: ignore[arg-type]
        self.assertEqual(get_job(second["job_id"]), second)  # type: ignore[arg-type]

    def test_set_job_commit_sha_raises_for_missing_job(self) -> None:
        with self.assertRaises(JobNotFoundError):
            set_job_commit_sha("00000000-0000-0000-0000-000000000000", "abc123")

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
