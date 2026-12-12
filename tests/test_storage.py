from contextlib import closing
from datetime import datetime
import sqlite3
import tempfile
import unittest
from pathlib import Path

from catalog_pipeline.models import JobRecord, RejectedRecord
from catalog_pipeline.storage import Storage


class TestStorage(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_catalog.db"
        self.storage = Storage(self.db_path)
        self.storage.create_table()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_create_table_creates_expected_tables(self) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                """
            ).fetchall()

        table_names = {row[0] for row in rows}
        self.assertTrue(
            {"snapshot_records", "job_records", "rejected_records"}.issubset(table_names)
        )

    def test_create_table_is_idempotent(self) -> None:
        self.storage.create_table()

        with closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table' AND name = 'job_records'
                """
            ).fetchall()

        self.assertEqual(len(rows), 1)

    def test_foreign_key_enforced_for_job_records(self) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("PRAGMA foreign_keys = ON")
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO job_records (
                        snapshot_id, id, position, company, url, source
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (999, "job-1", "Python Developer", "Acme", "https://example.com", "remote-ok"),
                )

    def test_create_snapshot_returns_incremental_ids(self) -> None:
        first_id = self.storage.create_snapshot("2026-12-12T00:00:00+00:00")
        second_id = self.storage.create_snapshot("2026-12-12T01:00:00+00:00")

        self.assertIsInstance(first_id, int)
        self.assertEqual(second_id, first_id + 1)

    def test_save_and_get_job_records_preserves_fields_and_tags(self) -> None:
        snapshot_id = self.storage.create_snapshot("2026-12-12T00:00:00+00:00")
        jobs = [
            JobRecord(
                id="job-1",
                position="Backend Engineer",
                company="Example Corp",
                url="https://example.com/jobs/1",
                location="Remote",
                salary_min=80000,
                salary_max=110000,
                posted_at=datetime(2026, 12, 10),
                apply_url="https://example.com/jobs/1/apply",
                tags=("python", "sqlite"),
                source="remote-ok",
            )
        ]

        saved_count = self.storage.save_job_records(snapshot_id, jobs)
        fetched_jobs = self.storage.get_job_records(snapshot_id)

        self.assertEqual(saved_count, 1)
        self.assertEqual(fetched_jobs, jobs)
        self.assertIsInstance(fetched_jobs[0].tags, tuple)

    def test_same_job_id_allowed_across_different_snapshots(self) -> None:
        snap_1 = self.storage.create_snapshot("2026-12-12T00:00:00+00:00")
        snap_2 = self.storage.create_snapshot("2026-12-12T01:00:00+00:00")

        job_v1 = JobRecord(
            id="job-10",
            position="Python Developer",
            company="Example Corp",
            url="https://example.com/jobs/10",
            location="Remote",
            salary_min=70000,
            salary_max=90000,
            posted_at=datetime(2026, 12, 10),
            apply_url="https://example.com/jobs/10/apply",
            tags=("python",),
            source="remote-ok",
        )
        job_v2 = JobRecord(
            id="job-10",
            position="Senior Python Developer",
            company="Example Corp",
            url="https://example.com/jobs/10",
            location="Remote",
            salary_min=95000,
            salary_max=120000,
            posted_at=datetime(2026, 12, 11),
            apply_url="https://example.com/jobs/10/apply",
            tags=("python", "backend"),
            source="remote-ok",
        )

        self.storage.save_job_records(snap_1, [job_v1])
        self.storage.save_job_records(snap_2, [job_v2])

        self.assertEqual(self.storage.get_job_records(snap_1), [job_v1])
        self.assertEqual(self.storage.get_job_records(snap_2), [job_v2])

    def test_save_rejected_records_inserts_rows(self) -> None:
        snapshot_id = self.storage.create_snapshot("2026-12-12T00:00:00+00:00")
        rejected = [
            RejectedRecord(
                raw_data={"id": "bad-1", "title": ""},
                reason="missing position",
            )
        ]

        saved_count = self.storage.save_rejected_records(
            snapshot_id,
            rejected,
            created_at="2026-12-12T00:05:00+00:00",
        )

        self.assertEqual(saved_count, 1)
        with closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute(
                """
                SELECT snapshot_id, reason
                FROM rejected_records
                WHERE snapshot_id = ?
                """,
                (snapshot_id,),
            ).fetchall()

        self.assertEqual(rows, [(snapshot_id, "missing position")])


if __name__ == "__main__":
    unittest.main()