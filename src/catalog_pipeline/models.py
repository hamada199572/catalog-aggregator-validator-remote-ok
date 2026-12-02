
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Tuple, Optional



@dataclass(frozen=True, slots=True)
class JobRecord:
    """Normalized and validated job listing.

    - Fields are immutable after creation (`frozen=True`).
    - ``__slots__`` reduces memory usage for large collections.
    - ``tags`` is stored as a ``tuple`` so the whole dataclass stays
      hash‑able and can be placed in sets or used as a dict key.
    """

    id: str
    position: str
    company: str
    url: str
    location: Optional[str] = None
    salary_min: Optional[int] = None  
    salary_max: Optional[int] = None
    posted_at: Optional[datetime] = None  
    apply_url: Optional[str] = None
    tags: Tuple[str, ...] = field(default_factory=tuple)
    source: str = "remoteok"


@dataclass(frozen=True, slots=True)
class RejectedRecord:
    """Raw record that failed validation together with a reason.

    ``raw_data`` keeps the original dictionary for debugging.  It is not
    hash‑able, therefore ``RejectedRecord`` should **not** be placed in a
    ``set`` directly; use the ``id`` field from the raw data if needed.
    """

    raw_data: dict[str, Any]
    reason: Optional[str] = None


@dataclass(frozen=True, slots=True)
class ModifiedRecord:
    """Represents a record whose monitored fields changed between snapshots.

    ``changes`` maps a field name to a ``(old, new)`` tuple.
    """

    record_id: str
    changes: Tuple[Tuple[str, Any, Any], ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class DiffResult:
    """Summary of added, removed, and modified records between two snapshots.
    All collections are stored as tuples to keep the dataclass hashable.
    """

    added: Tuple[JobRecord, ...] = field(default_factory=tuple)
    removed: Tuple[JobRecord, ...] = field(default_factory=tuple)
    modified: Tuple[ModifiedRecord, ...] = field(default_factory=tuple)
