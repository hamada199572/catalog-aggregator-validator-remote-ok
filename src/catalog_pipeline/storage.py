from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sqlite3
from typing import Iterable

from catalog_pipeline.models import JobRecord, RejectedRecord

logger = logging.getLogger(__name__)


def _serialize_posted_at(value: datetime | str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _deserialize_posted_at(value: datetime | str | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value)


class Storage:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)

    def connect(self) -> sqlite3.Connection:
        try:
            if str(self.db_path) != ":memory:":
                self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except sqlite3.Error:
            logger.exception("Failed to connect to database at %s", self.db_path)
            raise

    def _create_schema(self, conn: sqlite3.Connection) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS snapshot_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS job_records (
                snapshot_id INTEGER NOT NULL,
                id TEXT NOT NULL,
                position TEXT NOT NULL,
                company TEXT NOT NULL,
                url TEXT NOT NULL,
                location TEXT,
                salary_min INTEGER,
                salary_max INTEGER,
                posted_at TEXT,
                apply_url TEXT,
                tags TEXT,
                source TEXT NOT NULL,
                PRIMARY KEY (snapshot_id, id),
                FOREIGN KEY (snapshot_id) REFERENCES snapshot_records(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS rejected_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                snapshot_id INTEGER NOT NULL,
                raw_data TEXT NOT NULL,
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (snapshot_id) REFERENCES snapshot_records(id) ON DELETE CASCADE
            )
            """
        )

    def create_table(self) -> None:
        try:
            with closing(self.connect()) as conn:
                with conn:
                    self._create_schema(conn)
        except sqlite3.Error:
            logger.exception("Failed to create database schema")
            raise

    def create_snapshot(self, created_at: str | None = None) -> int:
        timestamp = created_at or datetime.now(timezone.utc).isoformat()
        try:
            with closing(self.connect()) as conn:
                with conn:
                    cursor = conn.execute(
                        """
                        INSERT INTO snapshot_records (created_at)
                        VALUES (?)
                        """,
                        (timestamp,),
                    )
                    if cursor.lastrowid is None:
                        raise sqlite3.Error("Failed to retrieve newly created snapshot id")
                    return int(cursor.lastrowid)
        except sqlite3.Error:
            logger.exception("Failed to create snapshot record")
            raise

    def save_job_records(self, snapshot_id: int, records: Iterable[JobRecord]) -> int:
        rows = [
            (
                snapshot_id,
                record.id,
                record.position,
                record.company,
                record.url,
                record.location,
                record.salary_min,
                record.salary_max,
                _serialize_posted_at(record.posted_at),
                record.apply_url,
                json.dumps(list(record.tags)),
                record.source,
            )
            for record in records
        ]
        try:
            with closing(self.connect()) as conn:
                with conn:
                    conn.executemany(
                        """
                        INSERT OR REPLACE INTO job_records (
                            snapshot_id,
                            id,
                            position,
                            company,
                            url,
                            location,
                            salary_min,
                            salary_max,
                            posted_at,
                            apply_url,
                            tags,
                            source
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        rows,
                    )
            return len(rows)
        except sqlite3.Error:
            logger.exception("Failed to save job records for snapshot %s", snapshot_id)
            raise

    def save_rejected_records(
        self,
        snapshot_id: int,
        records: Iterable[RejectedRecord],
        created_at: str | None = None,
    ) -> int:
        timestamp = created_at or datetime.now(timezone.utc).isoformat()
        rows = [
            (
                snapshot_id,
                json.dumps(record.raw_data, ensure_ascii=False),
                record.reason,
                timestamp,
            )
            for record in records
        ]
        try:
            with closing(self.connect()) as conn:
                with conn:
                    conn.executemany(
                        """
                        INSERT INTO rejected_records (
                            snapshot_id,
                            raw_data,
                            reason,
                            created_at
                        )
                        VALUES (?, ?, ?, ?)
                        """,
                        rows,
                    )
            return len(rows)
        except sqlite3.Error:
            logger.exception("Failed to save rejected records for snapshot %s", snapshot_id)
            raise

    def get_job_records(self, snapshot_id: int) -> list[JobRecord]:
        try:
            with closing(self.connect()) as conn:
                rows = conn.execute(
                    """
                    SELECT
                        id,
                        position,
                        company,
                        url,
                        location,
                        salary_min,
                        salary_max,
                        posted_at,
                        apply_url,
                        tags,
                        source
                    FROM job_records
                    WHERE snapshot_id = ?
                    ORDER BY id ASC
                    """,
                    (snapshot_id,),
                ).fetchall()

            results: list[JobRecord] = []
            for row in rows:
                raw_tags = json.loads(row["tags"]) if row["tags"] else ()
                results.append(
                    JobRecord(
                        id=row["id"],
                        position=row["position"],
                        company=row["company"],
                        url=row["url"],
                        location=row["location"],
                        salary_min=row["salary_min"],
                        salary_max=row["salary_max"],
                        posted_at=_deserialize_posted_at(row["posted_at"]),
                        apply_url=row["apply_url"],
                        tags=tuple(raw_tags),
                        source=row["source"],
                    )
                )
            return results
        except sqlite3.Error:
            logger.exception("Failed to fetch job records for snapshot %s", snapshot_id)
            raise