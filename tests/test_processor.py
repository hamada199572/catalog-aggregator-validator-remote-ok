import unittest
from datetime import datetime

from catalog_pipeline.models import JobRecord, RejectedRecord
from catalog_pipeline.processor import (
    _clean_str,
    _normalize_salary,
    _normalize_tags,
    _parse_date,
    process_batch,
    process_job,
)


class TestProcessor(unittest.TestCase):
    """Unit tests for job normalization, single-item processing, and batch processing."""

    def test_clean_str(self) -> None:
        self.assertEqual(_clean_str("  Python Developer  "), "Python Developer")
        self.assertIsNone(_clean_str("   "))
        self.assertIsNone(_clean_str(""))
        self.assertIsNone(_clean_str(None))
        self.assertIsNone(_clean_str(123))

    def test_normalize_salary(self) -> None:
        self.assertEqual(_normalize_salary(5000), 5000)
        self.assertEqual(_normalize_salary(" 12,500 "), 12500)
        self.assertEqual(_normalize_salary(8500.9), 8500)
        self.assertIsNone(_normalize_salary(0))
        self.assertIsNone(_normalize_salary(-100))
        self.assertIsNone(_normalize_salary(True))
        self.assertIsNone(_normalize_salary(float("nan")))
        self.assertIsNone(_normalize_salary(float("inf")))
        self.assertIsNone(_normalize_salary("not-a-number"))
        self.assertIsNone(_normalize_salary(None))

    def test_normalize_tags(self) -> None:
        self.assertEqual(
            _normalize_tags(" Python, backend , PYTHON , , api "),
            ("python", "backend", "api"),
        )
        self.assertEqual(
            _normalize_tags(["Remote", "python", "remote", None, 42]),
            ("remote", "python"),
        )
        self.assertEqual(_normalize_tags(None), ())
        self.assertEqual(_normalize_tags(123), ())

    def test_parse_date(self) -> None:
        self.assertEqual(
            _parse_date("2026-12-01"),
            datetime(2026, 12, 1, 0, 0, 0),
        )
        self.assertEqual(
            _parse_date("2026-12-01T14:30:00"),
            datetime(2026, 12, 1, 14, 30, 0),
        )
        self.assertIsNone(_parse_date("invalid-date"))
        self.assertIsNone(_parse_date("   "))
        self.assertIsNone(_parse_date(None))

    def test_process_job_valid(self) -> None:
        raw_job = {
            "id": " job-1 ",
            "position": " Backend Engineer ",
            "company": " Acme Corp ",
            "url": " https://example.com/jobs/1 ",
            "location": " Remote ",
            "salary_min": "60,000",
            "salary_max": 90000,
            "posted_at": "2026-12-01",
            "apply_url": " https://example.com/apply/1 ",
            "tags": ["Python", "SQL", "python"],
        }
        result = process_job(raw_job)

        self.assertIsInstance(result, JobRecord)
        assert isinstance(result, JobRecord)
        self.assertEqual(result.id, "job-1")
        self.assertEqual(result.position, "Backend Engineer")
        self.assertEqual(result.company, "Acme Corp")
        self.assertEqual(result.url, "https://example.com/jobs/1")
        self.assertEqual(result.location, "Remote")
        self.assertEqual(result.salary_min, 60000)
        self.assertEqual(result.salary_max, 90000)
        self.assertEqual(result.posted_at, datetime(2026, 12, 1, 0, 0, 0))
        self.assertEqual(result.apply_url, "https://example.com/apply/1")
        self.assertEqual(result.tags, ("python", "sql"))
        self.assertEqual(result.source, "remoteok")

    def test_process_job_rejected_non_dict_and_missing_fields(self) -> None:
        non_dict_result = process_job("not-a-dict")
        self.assertIsInstance(non_dict_result, RejectedRecord)
        assert isinstance(non_dict_result, RejectedRecord)
        self.assertEqual(non_dict_result.raw_data, {})

        missing_result = process_job({"id": "1", "position": "Dev"})
        self.assertIsInstance(missing_result, RejectedRecord)
        assert isinstance(missing_result, RejectedRecord)
        self.assertEqual(missing_result.raw_data["id"], "1")

    def test_process_batch_separates_valid_and_rejected(self) -> None:
        items = [
            {
                "id": "1",
                "position": "Data Engineer",
                "company": "DataCo",
                "url": "https://example.com/1",
            },
            "invalid-item",
            {
                "id": "2",
                "company": "MissingTitleCo",
                "url": "https://example.com/2",
            },
        ]

        valid, rejected = process_batch(items)

        self.assertEqual(len(valid), 1)
        self.assertEqual(len(rejected), 2)
        self.assertEqual(valid[0].id, "1")

    def test_process_batch_rejects_non_iterable_or_str(self) -> None:
        with self.assertRaises(TypeError):
            process_batch(None)  # type: ignore[arg-type]

        with self.assertRaises(TypeError):
            process_batch("abc")


if __name__ == "__main__":
    unittest.main()