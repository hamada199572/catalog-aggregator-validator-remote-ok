from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

from catalog_pipeline.fetcher import fetch_remoteok_jobs
from catalog_pipeline.processor import process_batch
from catalog_pipeline.storage import Storage

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = Path("data/catalog.db")
DEFAULT_SOURCE = "remoteok"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="catalog-pipeline",
        description="Fetch or load job records, validate them, and store snapshot results.",
    )
    parser.add_argument(
        "--input",
        required=False,
        default=None,
        type=Path,
        help="Optional path to a JSON input file. If omitted, fetches directly from RemoteOK.",
    )
    parser.add_argument(
        "--db",
        default=DEFAULT_DB_PATH,
        type=Path,
        help="Path to the SQLite database file.",
    )
    parser.add_argument(
        "--source",
        default=DEFAULT_SOURCE,
        type=str,
        help="Source label attached to processed job records.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity level.",
    )
    return parser


def configure_logging(level_name: str) -> None:
    level = getattr(logging, level_name.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def load_raw_records(input_path: Path | None, source: str) -> list[dict[str, Any]]:
    if input_path is None:
        raw_items = fetch_remoteok_jobs()
    else:
        content = input_path.read_text(encoding="utf-8")
        data = json.loads(content)
        if not isinstance(data, list):
            raise ValueError("Input JSON must be a list of job objects.")
        raw_items = [item for item in data if isinstance(item, dict)]

    prepared: list[dict[str, Any]] = []
    for item in raw_items:
        item_copy = dict(item)
        item_copy.setdefault("source", source)
        prepared.append(item_copy)
    return prepared


def run_pipeline(input_path: Path | None, db_path: Path, source: str) -> dict[str, int]:
    raw_items = load_raw_records(input_path, source=source)
    accepted, rejected = process_batch(raw_items)

    storage = Storage(db_path)
    storage.create_table()
    snapshot_id = storage.create_snapshot()
    saved_jobs = storage.save_job_records(snapshot_id, accepted)
    saved_rejected = storage.save_rejected_records(snapshot_id, rejected)

    logger.info(
        "Snapshot %s completed: %s accepted, %s rejected",
        snapshot_id,
        saved_jobs,
        saved_rejected,
    )
    return {
        "snapshot_id": snapshot_id,
        "accepted": saved_jobs,
        "rejected": saved_rejected,
    }


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_logging(args.log_level)

    try:
        summary = run_pipeline(
            input_path=args.input,
            db_path=args.db,
            source=args.source,
        )
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        logger.error("Pipeline failed: %s", exc)
        return 1

    print(
        f"Snapshot #{summary['snapshot_id']} saved: "
        f"{summary['accepted']} accepted, {summary['rejected']} rejected."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())