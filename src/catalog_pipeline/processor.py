from collections.abc import Iterable
from datetime import date, datetime
import math
from typing import Any

from catalog_pipeline.models import JobRecord, RejectedRecord


def _clean_str(value: Any) -> str | None:
    """Clean string value, returning None if empty or not a string."""
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned if cleaned else None


def _normalize_salary(value: Any) -> int | None:
    """Normalize a raw salary value into a positive integer, or None if invalid.

    Converts numeric inputs or numeric strings (with optional commas and
    whitespace) to a positive ``int``. Booleans, non-positive values (including
    ``0``), non-finite floats (``NaN``/``inf``), and unparseable values
    return ``None``.
    """
    if value is None or isinstance(value, bool):
        return None

    number: float | None = None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        cleaned = value.replace(",", "").strip()
        if cleaned:
            try:
                number = float(cleaned)
            except ValueError:
                return None

    if number is None or not math.isfinite(number) or number <= 0:
        return None

    return int(number)


def _normalize_tags(value: Any) -> tuple[str, ...]:
    """Normalize raw tags into a deduplicated tuple of lowercase strings."""
    if value is None:
        return ()

    if isinstance(value, str):
        raw_tags = value.split(",")
    elif isinstance(value, (list, tuple)):
        raw_tags = value
    else:
        return ()

    cleaned_tags: list[str] = []
    for tag in raw_tags:
        cleaned_tag = _clean_str(tag)
        if cleaned_tag is None:
            continue

        normalized_tag = cleaned_tag.lower()
        if normalized_tag not in cleaned_tags:
            cleaned_tags.append(normalized_tag)

    return tuple(cleaned_tags)


def _parse_date(value: Any) -> datetime | None:
    """Parse an ISO date or datetime string into a ``datetime`` object, or ``None``."""
    if not isinstance(value, str):
        return None

    cleaned = value.strip()
    if not cleaned:
        return None

    try:
        parsed_date = date.fromisoformat(cleaned)
        return datetime.combine(parsed_date, datetime.min.time())
    except ValueError:
        pass

    try:
        return datetime.fromisoformat(cleaned)
    except ValueError:
        return None


def process_job(value: Any) -> JobRecord | RejectedRecord:
    """Process a raw job dictionary into a validated ``JobRecord`` or ``RejectedRecord``."""
    if not isinstance(value, dict):
        return RejectedRecord({}, reason="Item is not a dictionary")

    job_id = _clean_str(value.get("id"))
    position = _clean_str(value.get("position"))
    company = _clean_str(value.get("company"))
    url = _clean_str(value.get("url"))
    location = _clean_str(value.get("location"))
    salary_min = _normalize_salary(value.get("salary_min"))
    salary_max = _normalize_salary(value.get("salary_max"))
    posted_at = _parse_date(value.get("posted_at"))
    apply_url = _clean_str(value.get("apply_url"))
    tags = _normalize_tags(value.get("tags"))
    source = _clean_str(value.get("source")) or "remoteok"

    if not job_id or not position or not company or not url:
        return RejectedRecord(
            value,
            reason="Missing required fields: id, position, company, or url",
        )

    return JobRecord(
        id=job_id,
        position=position,
        company=company,
        url=url,
        location=location,
        salary_min=salary_min,
        salary_max=salary_max,
        posted_at=posted_at,
        apply_url=apply_url,
        tags=tags,
        source=source,
    )


def process_batch(values: Iterable[Any]) -> tuple[list[JobRecord], list[RejectedRecord]]:
    """Process a batch of raw job dictionaries into validated records.

    Returns a tuple of two lists:
    - The first list contains valid ``JobRecord`` instances.
    - The second list contains ``RejectedRecord`` instances for invalid items.
    """

    if not isinstance(values, Iterable) or isinstance(values, (str, bytes)):
        raise TypeError("Expected an iterable of job items")
    valid_records: list[JobRecord] = []
    rejected_records: list[RejectedRecord] = []

    for value in values:
        result = process_job(value)
        if isinstance(result, JobRecord):
            valid_records.append(result)
        else:
            rejected_records.append(result)

    return valid_records, rejected_records