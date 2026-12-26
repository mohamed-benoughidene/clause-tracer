"""The user state shapes: a suggestion and the saved message (stage 11, system design 3.4).

Both are frozen, slotted and keyword-only. A suggestion holds the AI's
wording with its written-by value, and the message keeps its ticks, tone and
text as user state (ADR 0016, Spec 4.6 and 4.7).
"""

import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from clause_tracer.core.enums import Level, Tone, WrittenBy
from clause_tracer.core.ids import ClauseId, PositionId, ReviewId
from clause_tracer.core.wording import Wording

DIGEST_PATTERN = re.compile(r"[0-9a-f]{64}")


class SuggestionState(StrEnum):
    """Where a suggestion is in the name gate and the re-check (Spec 4.6)."""

    NOT_RECHECKED = "not_rechecked"
    CHECKED = "checked"
    UNSURE = "unsure"


class SuggestionFlag(StrEnum):
    """Why a suggestion is unsure (Spec 4.6)."""

    EDIT_NOT_APPLIED = "edit_not_applied"
    REFERENCE_DROPPED = "reference_dropped"
    REFERENCE_UNKNOWN = "reference_unknown"
    TERM_DROPPED = "term_dropped"
    SCAN_FAILED = "scan_failed"
    CLAUSES_CHANGED = "clauses_changed"
    NOT_MISSING = "not_missing"


@dataclass(frozen=True, slots=True, kw_only=True)
class SuggestionLevel:
    """The label that a re-check gave one position. Information only (Spec 4.6)."""

    position_id: PositionId
    level: Level


@dataclass(frozen=True, slots=True, kw_only=True)
class Suggestion:
    """One AI rewrite of a clause, with the positions it touches and their new levels."""

    review_id: ReviewId
    clause_id: ClauseId
    schema_version: int
    instruction: Wording | None
    after: Wording
    affected: tuple[PositionId, ...]
    levels: tuple[SuggestionLevel, ...]
    state: SuggestionState
    flags: tuple[SuggestionFlag, ...]
    changed_at: datetime

    def __post_init__(self) -> None:
        if self.instruction is not None and self.instruction.written_by is not WrittenBy.USER:
            raise ValueError("an instruction is written by the user")
        if self.after.written_by is WrittenBy.CODE:
            raise ValueError("a rewrite is written by the AI or the user")
        if self.state is SuggestionState.UNSURE and not self.flags:
            raise ValueError("an unsure suggestion names at least one flag")
        if self.flags and self.state is not SuggestionState.UNSURE:
            raise ValueError("only an unsure suggestion has flags")
        if self.affected != tuple(sorted(set(self.affected))):
            raise ValueError("affected must be sorted, with no repeat")
        if self.levels and tuple(item.position_id for item in self.levels) != self.affected:
            raise ValueError("levels must name the affected positions in order")
        if self.state is SuggestionState.NOT_RECHECKED and self.levels:
            raise ValueError("a suggestion not re-checked has no levels")


@dataclass(frozen=True, slots=True, kw_only=True)
class NewClause:
    """One clause the AI wrote for a position the contract does not mention (12d-M3-T2).

    It follows the rules of `Suggestion` for who wrote the text, the flags and
    the state. `level` is the label that the re-check gave the position.
    """

    review_id: ReviewId
    position_id: PositionId
    schema_version: int
    instruction: Wording | None
    after: Wording
    level: Level | None
    state: SuggestionState
    flags: tuple[SuggestionFlag, ...]
    changed_at: datetime

    def __post_init__(self) -> None:
        if self.instruction is not None and self.instruction.written_by is not WrittenBy.USER:
            raise ValueError("an instruction is written by the user")
        if self.after.written_by is WrittenBy.CODE:
            raise ValueError("a new clause is written by the AI or the user")
        if self.state is SuggestionState.UNSURE and not self.flags:
            raise ValueError("an unsure new clause names at least one flag")
        if self.flags and self.state is not SuggestionState.UNSURE:
            raise ValueError("only an unsure new clause has flags")
        if self.state is SuggestionState.NOT_RECHECKED and self.level is not None:
            raise ValueError("a new clause not re-checked has no level")


@dataclass(frozen=True, slots=True, kw_only=True)
class NotCoveredRead:
    """The tick "I've read the N not-covered parts", when the review showed `count` parts.

    A review with no record is a review whose tick is not set.
    """

    review_id: ReviewId
    schema_version: int
    count: int
    changed_at: datetime

    def __post_init__(self) -> None:
        if self.count < 0:
            raise ValueError("count must be 0 or more")


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageState:
    """The message the user keeps: its ticks, tone, names, text and the labels it came from."""

    review_id: ReviewId
    schema_version: int
    ticked: tuple[str, ...]
    tone: Tone
    to_name: str | None
    from_name: str | None
    text: Wording
    original: Wording | None
    labels_digest: str
    changed_at: datetime

    def __post_init__(self) -> None:
        if self.ticked != tuple(sorted(set(self.ticked))):
            raise ValueError("ticked must be sorted, with no repeat")
        if self.original is not None and self.original.written_by is not WrittenBy.CODE:
            raise ValueError("the original message is written by code")
        if DIGEST_PATTERN.fullmatch(self.labels_digest) is None:
            raise ValueError("labels_digest must be 64 lower-case hex characters")
