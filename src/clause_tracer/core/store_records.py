"""The store's own shapes (stage 6, system design 5.1).

Every shape is frozen, slotted and keyword-only, with the fields of the
stage 6 plan in that order. Raw records are append-only (D1); user state is
replaced (section 5.1).
"""

from dataclasses import dataclass
from datetime import datetime

from clause_tracer.core.enums import (
    CheckDecision,
    Level,
    PrivacyMode,
    RawKind,
    ReviewStatus,
    WrittenBy,
)
from clause_tracer.core.ids import PlaybookId, PositionId, RecordId, ReviewId
from clause_tracer.core.wording import Wording


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewRow:
    """A review's own row: its status, playbook, privacy mode and real last change."""

    review_id: ReviewId
    schema_version: int
    name: str
    status: ReviewStatus
    playbook_id: PlaybookId
    privacy_mode: PrivacyMode
    created_at: datetime
    last_change: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class RawRecord:
    """Raw data other than AI records, append-only (section 5.1, D1)."""

    record_id: RecordId
    schema_version: int
    review_id: ReviewId
    kind: RawKind
    payload: bytes
    saved_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class DerivedRecord:
    """A step's output, rebuildable from raw, found by cache key or by step (section 7, D2)."""

    record_id: RecordId
    schema_version: int
    review_id: ReviewId
    step: str
    step_version: int
    cache_key: str
    output: bytes
    finished_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class PositionCheck:
    """The user's decision, label and note for one position (section 5.1, Spec 4.4)."""

    review_id: ReviewId
    position_id: PositionId
    schema_version: int
    decision: CheckDecision | None
    your_label: Level | None
    note: Wording | None
    changed_at: datetime

    def __post_init__(self) -> None:
        if self.decision is CheckDecision.CHANGED and self.your_label is None:
            raise ValueError("a changed decision needs your_label")
        if self.decision is not CheckDecision.CHANGED and self.your_label is not None:
            raise ValueError("your_label is set only for a changed decision")
        if self.note is not None and self.note.written_by is not WrittenBy.USER:
            raise ValueError("a note is written by the user")


@dataclass(frozen=True, slots=True, kw_only=True)
class AutoDeletePolicy:
    """The auto-delete value last applied, and the higher value held after a lowering (Spec 9)."""

    schema_version: int
    days: int
    previous_days: int | None
    lowered_at: datetime | None
