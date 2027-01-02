"""The reply models of the checking steps (S8-M2-T3).

Every reply model is a strict, frozen Pydantic model that forbids extra
fields. The registry below is filled by M4 to M6; the schema test builds
each one.
"""

import re
from collections.abc import Container
from typing import ClassVar, Final

from pydantic import BaseModel, ConfigDict

# A lettered part: a roman numeral or one letter, in round brackets or not.
# The roman numeral must start and end with a roman letter, so it is never empty.
_ROMAN_PART: Final[str] = (
    r"(?=[ivxlcdm])m{0,3}(?:cm|cd|d?c{0,3})(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})(?<=[ivxlcdm])"
)
_PART_BODY: Final[str] = rf"(?:{_ROMAN_PART}|[a-z])"
# A part with no brackets ends where its letters end, so a word such as "and" is no part.
_PART: Final[str] = rf"(?:\({_PART_BODY}\)|{_PART_BODY}(?![a-z]))"
_PARTS_AFTER_ID: Final[re.Pattern[str]] = re.compile(rf"(?:[ .]?{_PART})+", re.IGNORECASE)


def _id_before_bracketed_text(item: str, known: Container[str]) -> str | None:
    """The known id in square brackets at the start of the text, when the rest repeats it.

    The prompts write the head of a clause as its id in brackets and then its number.
    """

    if not item.startswith("["):
        return None
    close = item.find("]")
    if close < 0:
        return None
    inside = item[1:close]
    rest = item[close + 1 :].strip().rstrip(".")
    repeats_the_id = bool(rest) and inside.endswith(rest)
    return inside if inside in known and repeats_the_id else None


def bare_id(item: str, known: Container[str]) -> str:
    """A clause or position id without the square brackets of the prompts.

    Only one pair is taken off, and only when the text inside is a known id.
    A known id in brackets at the start of a longer text is read as that id,
    when the rest repeats the id or its last part (as in "[2] 2").
    """

    if item in known:
        return item
    inside = item[1:-1]
    is_bracketed = item.startswith("[") and item.endswith("]")
    if is_bracketed and inside in known:
        return inside
    leading = _id_before_bracketed_text(item, known)
    return item if leading is None else leading


def clause_id_with_part(item: str, known: Container[str]) -> str:
    """A clause id with lettered parts after it, read as the clause it belongs to.

    Input:   one id as the AI wrote it; the known clause ids.
    Output:  the id as `bare_id` gives it when that is known. Else the longest
             known clause id at the start, when lettered parts follow it (as
             in "9a", "10a iii", "10a.iii" or "9(a)(iii)"). Else the id as
             `bare_id` gives it. A part is never a digit: "9.1" is not "9".
    Raises:  nothing.
    Effects: none (T1).
    """

    plain = bare_id(item, known)
    if plain in known:
        return plain
    for end in range(len(plain) - 1, 0, -1):
        head = plain[:end]
        # Only a clause with a number has parts, so "Annex" is never read as a clause "A".
        holds_a_number = any(letter.isdigit() for letter in head)
        if holds_a_number and head in known and _PARTS_AFTER_ID.fullmatch(plain[end:]):
            return head
    return plain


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
