import unittest
from typing import cast
from unittest.mock import patch
from requests import ConnectionError, HTTPError, Response, Timeout

from catalog_pipeline.fetcher import fetch_remoteok_jobs


class FakeResponse:
    """Minimal mock HTTP response supporting context manager and status/JSON calls."""

    def __init__(self, payload, status_code=200, json_error=None):
        self._payload = payload
        self.status_code = status_code
        self._json_error = json_error

    def raise_for_status(self):
        if self.status_code >= 400:
            err = HTTPError(f"HTTP {self.status_code}")
            err.response = cast(Response, self)
            raise err

    def json(self):
        if self._json_error is not None:
            raise self._json_error
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return False


class TestFetchRemoteOKJobs(unittest.TestCase):
    """Unit tests for fetch_remoteok_jobs."""

    def test_filters_metadata_items_on_success(self):
        payload = [
            {"legal": "RemoteOK API terms"},
            {"id": "101", "position": "Python Developer"},
            {"id": "102", "company": "Acme"},
        ]
        fake_resp = FakeResponse(payload)

        with patch("catalog_pipeline.fetcher.requests.get", return_value=fake_resp) as mock_get:
            jobs = fetch_remoteok_jobs()

        self.assertEqual(len(jobs), 2)
        self.assertEqual([job["id"] for job in jobs], ["101", "102"])
        mock_get.assert_called_once()

    def test_retries_on_5xx_then_succeeds(self):
        responses = [
            FakeResponse([], status_code=503),
            FakeResponse([{"id": "201", "position": "Backend Engineer"}], status_code=200),
        ]

        with (
            patch("catalog_pipeline.fetcher.requests.get", side_effect=responses) as mock_get,
            patch("catalog_pipeline.fetcher.time.sleep") as mock_sleep,
        ):
            jobs = fetch_remoteok_jobs(max_retries=3)

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["id"], "201")
        self.assertEqual(mock_get.call_count, 2)
        mock_sleep.assert_called_once()

    def test_retries_on_connection_error_then_succeeds(self):
        side_effects = [
            ConnectionError("Network unreachable"),
            FakeResponse([{"id": "301"}], status_code=200),
        ]

        with (
            patch("catalog_pipeline.fetcher.requests.get", side_effect=side_effects) as mock_get,
            patch("catalog_pipeline.fetcher.time.sleep") as mock_sleep,
        ):
            jobs = fetch_remoteok_jobs(max_retries=3)

        self.assertEqual(jobs, [{"id": "301"}])
        self.assertEqual(mock_get.call_count, 2)
        mock_sleep.assert_called_once()

    def test_does_not_retry_on_4xx_error(self):
        fake_resp = FakeResponse([], status_code=404)

        with (
            patch("catalog_pipeline.fetcher.requests.get", return_value=fake_resp) as mock_get,
            patch("catalog_pipeline.fetcher.time.sleep") as mock_sleep,
        ):
            with self.assertRaises(RuntimeError):
                fetch_remoteok_jobs(max_retries=3)

        mock_get.assert_called_once()
        mock_sleep.assert_not_called()

    def test_raises_runtime_error_after_exhausting_retries(self):
        side_effects = [Timeout("Timed out"), Timeout("Timed out")]

        with (
            patch("catalog_pipeline.fetcher.requests.get", side_effect=side_effects) as mock_get,
            patch("catalog_pipeline.fetcher.time.sleep") as mock_sleep,
        ):
            with self.assertRaises(RuntimeError):
                fetch_remoteok_jobs(max_retries=2)

        self.assertEqual(mock_get.call_count, 2)
        mock_sleep.assert_called_once()

    def test_raises_value_error_on_invalid_json(self):
        fake_resp = FakeResponse(None, json_error=ValueError("Invalid JSON"))

        with patch("catalog_pipeline.fetcher.requests.get", return_value=fake_resp):
            with self.assertRaises(ValueError):
                fetch_remoteok_jobs(max_retries=2)

    def test_raises_value_error_when_max_retries_less_than_one(self):
        with self.assertRaises(ValueError):
            fetch_remoteok_jobs(max_retries=0)


if __name__ == "__main__":
    unittest.main()