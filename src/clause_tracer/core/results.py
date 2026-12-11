"""The review result shapes (system design 3.4).

One value after the quote check is a CheckedValue; the label rules of
Spec 5 turn values into verdicts and labels. The four match results
are separate types, so a failed call can never pass as "nothing found"
(I4, ADR 0012).
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from clause_tracer.core.enums import Answer, Level, ReasonCode, WrittenBy
from clause_tracer.core.ids import ClauseId, PositionId, SentenceId
from clause_tracer.core.link_map import OutsideDocument
from clause_tracer.core.playbook import Position
from clause_tracer.core.wording import Span


@dataclass(frozen=True, slots=True, kw_only=True)
class Evidence:
    """A confirmed quote; placed is false when it could not be marked on the page (ADR 0012)."""

    clause_id: ClauseId
    sentence_ids: tuple[SentenceId, ...]
    quote: Span
    placed: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckedValue:
    """One value after the quote check; the input of Rules 1, 2, 3, 5, 6 and 9.

    "None" reaches core as number == 0; "unlimited" is the unlimited field,
    which Rule 1 makes the worst value (decided 14 Nov 2026).
    """

    position_id: PositionId
    clause_id: ClauseId
    evidence: Evidence | None
    raw_value: str | None
    number: Decimal | None
    range_high: Decimal | None
    unit_as_written: str | None
    start_point_as_written: str | None
    answer: Answer | None
    condition: Span | None
    vague: bool
    amount: Decimal | None
    total: Decimal | None
    reasons: tuple[ReasonCode, ...]
    unlimited: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class JudgedLevel:
    """One AI judgement for a words position (Spec 6.1 step 9)."""

    position_id: PositionId
    clause_id: ClauseId
    evidence: Evidence | None
    level: Level


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchFound:
    """The position was found in the clauses named."""

    position_id: PositionId
    clause_ids: tuple[ClauseId, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class NothingFound:
    """Nothing was found; searches fills the "Where it was searched" panel."""

    position_id: PositionId
    searches: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchUnconfirmed:
    """The searches disagree; the label is unsure with MATCH_UNCONFIRMED (ADR 0012)."""

    position_id: PositionId
    clauses_to_read: tuple[ClauseId, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class CallFailed:
    """The call failed twice; its value becomes unsure (Spec 6.2)."""

    code: str


MatchResult = MatchFound | NothingFound | MatchUnconfirmed | CallFailed


@dataclass(frozen=True, slots=True, kw_only=True)
class PositionMatch:
    """One position's match result, in the match step's output."""

    position_id: PositionId
    result: MatchResult


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchOutcome:
    """The match step's output: one result for each position, the clauses
    that name the governing law, and the count of unknown ids dropped from
    the replies."""

    matches: tuple[PositionMatch, ...]
    governing_law: tuple[ClauseId, ...]
    dropped_ids: int


@dataclass(frozen=True, slots=True, kw_only=True)
class GoverningLaw:
    """The place the governing-law clause names, with its confirmed quote."""

    clause_id: ClauseId
    place: str
    evidence: Evidence


@dataclass(frozen=True, slots=True, kw_only=True)
class ExtractionOutcome:
    """The extraction step's output: the checked values, the positions whose
    call failed twice, the count of unknown ids dropped from the replies, the
    governing laws that were confirmed (one for each clause, in clause order),
    and the governing-law clauses whose place was not confirmed."""

    values: tuple[CheckedValue, ...]
    failed_positions: tuple[PositionId, ...]
    dropped_ids: int
    governing_laws: tuple[GoverningLaw, ...]
    unconfirmed_law_clauses: tuple[ClauseId, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class JudgeOutcome:
    """The judge step's output: the levels judged, the positions whose call
    failed twice, and the count of unknown ids dropped from the replies."""

    judged: tuple[JudgedLevel, ...]
    failed_positions: tuple[PositionId, ...]
    dropped_ids: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolLabel:
    """The label code picked for one position; written_by is AI only for words
    positions, which are drawn in pencil (ADR 0002)."""

    position_id: PositionId
    level: Level
    reasons: tuple[ReasonCode, ...]
    evidence: tuple[Evidence, ...]
    written_by: WrittenBy


@dataclass(frozen=True, slots=True, kw_only=True)
class NotCoveredClause:
    """A clause the playbook does not cover (ADR 0011)."""

    clause_id: ClauseId
    clause_type: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ClauseTypes:
    """The types step's output: one type for each clause the playbook does not
    cover, and the count of names dropped from the replies."""

    items: tuple[NotCoveredClause, ...]
    dropped_ids: int


@dataclass(frozen=True, slots=True, kw_only=True)
class UnreadableSpans:
    """The Rule 9 input: hidden, undecodable and look-alike spans of one document."""

    hidden: tuple[Span, ...]
    undecodable: tuple[Span, ...]
    lookalike: tuple[Span, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class LabelInput:
    """Everything the label rules need for one position, in one bundle (I3)."""

    position: Position
    match: MatchResult
    values: tuple[CheckedValue, ...]
    judged: tuple[JudgedLevel, ...]
    outside_documents: tuple[OutsideDocument, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ValueVerdict:
    """One value after Rules 1 to 3, 5, 6 and 9, before Rule 4 combines them.

    readable_value is None exactly when level is UNSURE; Rule 4 compares it
    to find clauses that disagree.
    """

    clause_id: ClauseId
    level: Level
    reasons: tuple[ReasonCode, ...]
    evidence: Evidence | None
    readable_value: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class SentTextRecord:
    """The text sent to the AI, with the map back to the placeholder text.

    to_placeholder and to_placeholder_end hold one entry for each code
    point of text: the first index, and the index after the last
    character, of the placeholder text that it stands for (S8-M3-T1,
    S8-M4-T6). Both maps are kept, so a caller can rebuild the SentText
    and cut a clause's slice of the sent text.
    """

    text: str
    to_placeholder: tuple[int, ...]
    to_placeholder_end: tuple[int, ...]


class PanelPart(StrEnum):
    """One sentence of a position's panel, and who wrote it (Spec 6.1 step 10)."""

    LEAD = "lead"
    SOURCE_LINE = "source_line"
    OTHER_LEVEL = "other_level"
    NOTE = "note"
    REASON = "reason"
    READING_1 = "reading_1"
    READING_2 = "reading_2"
    QUESTION = "question"
    WHAT_TO_CHECK = "what_to_check"
    MISSING_TEXT = "missing_text"
    PENCILLED_LINE = "pencilled_line"
    LAW = "law"


@dataclass(frozen=True, slots=True, kw_only=True)
class PanelText:
    """One sentence of the panel, with its author (ADR 0016)."""

    part: PanelPart
    text: str
    written_by: WrittenBy


@dataclass(frozen=True, slots=True, kw_only=True)
class PositionPanel:
    """Every sentence of one position's panel, in reading order."""

    position_id: PositionId
    parts: tuple[PanelText, ...]
