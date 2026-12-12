import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from catalog_pipeline.cli import build_parser, main
from catalog_pipeline.models import JobRecord, RejectedRecord
from catalog_pipeline.storage import Storage


class TestCLI(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base_path = Path(self.temp_dir.name)
        self.db_path = self.base_path / "catalog.db"
        self.input_path = self.base_path / "jobs.json"

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_build_parser_parses_arguments(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "--input",
                str(self.input_path),
                "--db",
                str(self.db_path),
                "--source",
                "remote-ok",
                "--log-level",
                "DEBUG",
            ]
        )
        self.assertEqual(args.input, self.input_path)
        self.assertEqual(args.db, self.db_path)
        self.assertEqual(args.source, "remote-ok")
        self.assertEqual(args.log_level, "DEBUG")

    def test_main_runs_pipeline_and_persists_records(self) -> None:
        sample_raw = [{"id": "1", "position": "Python Dev"}]
        self.input_path.write_text(json.dumps(sample_raw), encoding="utf-8")

        sample_accepted = [
            JobRecord(
                id="1",
                position="Python Dev",
                company="Acme",
                url="https://example.com/1",
                location="Remote",
                salary_min=None,
                salary_max=None,
                posted_at=None,
                apply_url=None,
                tags=("python",),
                source="remote-ok",
            )
        ]
        sample_rejected = [
            RejectedRecord(raw_data={"id": "2"}, reason="missing position")
        ]

        stdout_buffer = io.StringIO()
        with (
            patch("catalog_pipeline.cli.process_batch", return_value=(sample_accepted, sample_rejected)),
            redirect_stdout(stdout_buffer),
        ):
            exit_code = main(["--input", str(self.input_path), "--db", str(self.db_path)])

        self.assertEqual(exit_code, 0)
        self.assertIn("Snapshot #1 saved: 1 accepted, 1 rejected.", stdout_buffer.getvalue())

        storage = Storage(self.db_path)
        self.assertEqual(storage.get_job_records(1), sample_accepted)

    def test_main_returns_error_code_for_missing_input_file(self) -> None:
        missing_path = self.base_path / "does_not_exist.json"
        exit_code = main(["--input", str(missing_path), "--db", str(self.db_path)])
        self.assertEqual(exit_code, 1)


if __name__ == "__main__":
    unittest.main()