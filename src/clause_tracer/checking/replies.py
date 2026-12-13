"""The reply models of the checking steps (S8-M2-T3).

Every reply model is a strict, frozen Pydantic model that forbids extra
fields. The registry below is filled by M4 to M6; the schema test builds
each one.
"""

from collections.abc import Container
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


def bare_clause_id(item: str, known: Container[str]) -> str:
    """A clause id without the square brackets that the prompts write around it.

    Only one pair is taken off, and only when the text inside names a clause.
    """

    inside = item[1:-1]
    is_bracketed = item.startswith("[") and item.endswith("]")
    is_bracketed_clause = item not in known and is_bracketed and inside in known
    return inside if is_bracketed_clause else item


class PositionPassReply(BaseModel):
    """The clause ids that concern one position."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    SCHEMA_VERSION: ClassVar[int] = 1

    clause_ids: list[str]


class ClausePassItem(BaseModel):
    """One clause of a batch: the positions it concerns, and whether it
    names the governing law."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    clause_id: str
    position_ids: list[str]
    names_governing_law: bool


class ClausePassReply(BaseModel):
    """One batch of clauses, each with the positions it concerns."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    SCHEMA_VERSION: ClassVar[int] = 1

    clauses: list[ClausePassItem]


class PairReply(BaseModel):
    """The answer to one pair check: does the clause concern the position?"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    SCHEMA_VERSION: ClassVar[int] = 1

    answer: bool


class ExtractedValue(BaseModel):
    """One value the AI read from one clause (Spec 6.1 step 6b).

    Every field is present in the reply; a field the AI does not use is
    null or an empty list. `answer` is a plain text, parsed to `Answer`
    by code, so a text that is not a member reads as no answer.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    clause_id: str
    sentence_ids: list[str]
    quote: str
    raw_value: str | None
    unit_as_written: str | None
    start_point_as_written: str | None
    answer: str | None
    condition_quote: str | None
    vague: bool
    amount_text: str | None
    total_text: str | None


class ExtractReply(BaseModel):
    """The values of one extraction call, one item for each clause that gives one."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    SCHEMA_VERSION: ClassVar[int] = 1

    values: list[ExtractedValue]


class JudgeItem(BaseModel):
    """One clause's judgement for a words position (Spec 6.1 step 9)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    clause_id: str
    sentence_ids: list[str]
    quote: str
    level: str


class JudgeReply(BaseModel):
    """The judgements of one judge call, one item for each clause that gives one."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    SCHEMA_VERSION: ClassVar[int] = 1

    items: list[JudgeItem]


class WordsTextReply(BaseModel):
    """The AI text beside a words label (Spec 6.1 step 10)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    SCHEMA_VERSION: ClassVar[int] = 1

    reason: str
    reading_1: str
    reading_2: str
    question: str


class VagueTextReply(BaseModel):
    """The AI text beside a vague value: readings and a question, no reason."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    SCHEMA_VERSION: ClassVar[int] = 1

    reading_1: str
    reading_2: str
    question: str


class ClauseTypeItem(BaseModel):
    """One clause's type from the closed list (Spec 6.1 step 11)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    clause_id: str
    type: str


class ClauseTypeReply(BaseModel):
    """The types of one batch of clauses."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    SCHEMA_VERSION: ClassVar[int] = 1

    items: list[ClauseTypeItem]


class GoverningLawReply(BaseModel):
    """The place named by the governing-law clause, with its quote."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    SCHEMA_VERSION: ClassVar[int] = 1

    place: str | None
    quote: str | None
    clause_id: str | None


REPLY_MODELS: tuple[type[BaseModel], ...] = (
    PositionPassReply,
    ClausePassReply,
    PairReply,
    ExtractReply,
    JudgeReply,
    GoverningLawReply,
    WordsTextReply,
    VagueTextReply,
    ClauseTypeReply,
)
