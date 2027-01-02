"""The shapes of a report (Spec 4.7, system design 3.4).

`cli` builds a `ReportInput` from a review; `outputs` turns it into a PDF or
plain text. Every text field is already in the form the reader sees: names are
put back, and nothing here is a placeholder to restore.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from clause_tracer.core.enums import CheckDecision, Level
from clause_tracer.core.ids import PositionId
from clause_tracer.core.user_state import SuggestionState
from clause_tracer.core.wording import Wording


@dataclass(frozen=True, slots=True, kw_only=True)
class ReportItem:
    """One labelled position."""

    position_id: PositionId
    topic: str
    clause_number: str | None
    level: Level
    pencilled: bool
    why_by_ai: bool
    quote: str | None
    why: str
    decision: CheckDecision | None
    your_label: Level | None
    note: Wording | None
    condition: str | None = None

    def __post_init__(self) -> None:
        if self.decision is CheckDecision.CHANGED and self.your_label is None:
            raise ValueError("a changed decision needs your_label")
        if self.decision is not CheckDecision.CHANGED and self.your_label is not None:
            raise ValueError("your_label is set only for a changed decision")


@dataclass(frozen=True, slots=True, kw_only=True)
class ReportMissing:
    """One position that the contract does not mention.

    `level` is the label the user sees (the changed one when the user changed it).
    `decision` is None while the position is not checked.
    """

    topic: str
    why: str
    level: Level
    decision: CheckDecision | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ReportNotCovered:
    """The number of clauses of one type that the playbook does not cover."""

    clause_type: str
    count: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ReportSuggestion:
    """One saved suggestion, as the report shows it."""

    clause_number: str | None
    after: Wording
    state: SuggestionState
    # Set for a new clause (12d-M3-T4): it has no clause number, so it is listed with its topic.
    topic: str | None = None


class ReportPrivateMode(StrEnum):
    """The private mode line of a report: all steps on, all off, or some of each (stage 12d)."""

    ON = "on"
    OFF = "off"
    MIXED = "mixed"


@dataclass(frozen=True, slots=True, kw_only=True)
class ReportInput:
    """Everything one report needs, in the order of the playbook."""

    review_name: str
    playbook_name: str
    playbook_as_of: datetime
    private_mode: ReportPrivateMode
    include_notes: bool
    items: tuple[ReportItem, ...]
    missing: tuple[ReportMissing, ...]
    not_covered: tuple[ReportNotCovered, ...]
    suggestions: tuple[ReportSuggestion, ...]

    def __post_init__(self) -> None:
        if self.playbook_as_of.tzinfo is None:
            raise ValueError("datetime must be timezone-aware")


@dataclass(frozen=True, slots=True, kw_only=True)
class ReportMark:
    """One highlighted quote of the full report: a span of `contract_text`."""

    position_id: PositionId
    start: int
    end: int

    def __post_init__(self) -> None:
        if not 0 <= self.start < self.end:
            raise ValueError("a mark needs 0 <= start < end")


@dataclass(frozen=True, slots=True, kw_only=True)
class FullReportInput:
    """The summary and the whole contract with its highlights (Spec 4.7, Full contract)."""

    summary: ReportInput
    contract_text: str
    marks: tuple[ReportMark, ...]
