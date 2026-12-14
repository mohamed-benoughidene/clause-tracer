"""The answer key shapes and rules (S10-M1-T2).

A key holds the owner's answers. Code writes and checks the shapes; it
never reads a label from the app (Constitution T11).
"""

import dataclasses
import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction

from clause_tracer.core import (
    Direction,
    Level,
    NumberRule,
    Playbook,
    Position,
    PositionId,
    PositionType,
    WordsRule,
    YesNoRule,
    level_for_limits,
    worst_level,
)


class AnswerKind(StrEnum):
    """What the owner answered for one position."""

    NUMBERS = "numbers"
    YES = "yes"
    NO = "no"
    LEVEL = "level"
    MISSING = "missing"
    UNCLEAR = "unclear"


class KeyStatus(StrEnum):
    """How much of a key the owner has answered."""

    NOT_STARTED = "not_started"
    PARTLY = "partly"
    DONE = "done"
    STALE = "stale"


class AnswerKeyError(Exception):
    """One answer key could not be used, with a reason and no text."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"answer key: {reason}")
        self.reason = reason


@dataclass(frozen=True, slots=True, kw_only=True)
class Quote:
    """One span of contract text that the owner chose."""

    start: int
    end: int
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class KeyAnswer:
    """The owner's answer for one position."""

    position_id: PositionId
    rule_sha256: str
    kind: AnswerKind | None
    numbers: tuple[Decimal, ...]
    no_limit: bool
    level: Level | None
    quotes: tuple[Quote, ...]
    later: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class AnswerKey:
    """Every answer for one contract."""

    contract_id: str
    text_sha256: str
    answers: tuple[KeyAnswer, ...]


_ALLOWED_KINDS: dict[PositionType, frozenset[AnswerKind]] = {
    PositionType.NUMBER: frozenset({AnswerKind.NUMBERS, AnswerKind.MISSING, AnswerKind.UNCLEAR}),
    PositionType.YES_NO: frozenset(
        {AnswerKind.YES, AnswerKind.NO, AnswerKind.MISSING, AnswerKind.UNCLEAR}
    ),
    PositionType.WORDS: frozenset({AnswerKind.LEVEL, AnswerKind.MISSING}),
}


def rule_sha256(position: Position) -> str:
    """The hash of the rule that an answer was made against."""

    value = {
        "id": position.id,
        "type": position.type.value,
        "missing_level": position.missing_level.value,
        "rule": dataclasses.asdict(position.rule),
    }
    written = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(written.encode("utf-8")).hexdigest()


def check_answer(position: Position, answer: KeyAnswer, text: str) -> None:
    """Raise AnswerKeyError with the first reason the answer is not valid."""

    if answer.position_id != position.id:
        raise AnswerKeyError("wrong_position")
    if answer.kind is not None and answer.kind not in _ALLOWED_KINDS[position.type]:
        raise AnswerKeyError("wrong_kind")
    if answer.kind is AnswerKind.NUMBERS:
        if not answer.numbers and not answer.no_limit:
            raise AnswerKeyError("bad_numbers")
        if any(number < 0 for number in answer.numbers):
            raise AnswerKeyError("bad_numbers")
    elif answer.numbers or answer.no_limit:
        raise AnswerKeyError("bad_numbers")
    if answer.kind is AnswerKind.LEVEL:
        if answer.level is None:
            raise AnswerKeyError("bad_level")
    elif answer.level is not None:
        raise AnswerKeyError("bad_level")
    for quote in answer.quotes:
        if not 0 <= quote.start < quote.end <= len(text):
            raise AnswerKeyError("bad_quote")
        if text[quote.start : quote.end] != quote.text:
            raise AnswerKeyError("bad_quote")
    if answer.kind is AnswerKind.MISSING and answer.quotes:
        raise AnswerKeyError("quote_with_missing")


def is_answered(position: Position, answer: KeyAnswer) -> bool:
    """True when one answer is complete and still matches its rule."""

    if answer.rule_sha256 != rule_sha256(position):
        return False
    if answer.kind is None or answer.later:
        return False
    return answer.kind is AnswerKind.MISSING or bool(answer.quotes)


def derive_level(position: Position, answer: KeyAnswer) -> Level:
    """The label the owner's answer gives; raises ValueError without a kind."""

    if answer.kind is None:
        raise ValueError("no answer kind")
    if answer.kind is AnswerKind.MISSING:
        return position.missing_level
    if answer.kind is AnswerKind.UNCLEAR:
        return Level.UNSURE
    if answer.kind is AnswerKind.LEVEL:
        if answer.level is None:
            raise ValueError("level answer without a level")
        return answer.level

    rule = position.rule
    if isinstance(rule, YesNoRule):
        if answer.kind is AnswerKind.YES:
            return rule.yes_level
        if answer.kind is AnswerKind.NO:
            return rule.no_level
        raise ValueError("kind is not allowed for a yes/no rule")
    if isinstance(rule, WordsRule):
        raise ValueError("kind is not allowed for a words rule")
    if isinstance(rule, NumberRule):
        return _derive_number_level(rule, answer)
    raise ValueError("unknown rule")


def _derive_number_level(rule: NumberRule, answer: KeyAnswer) -> Level:
    if answer.no_limit:
        if rule.direction is Direction.LOWER_IS_BETTER:
            return Level.WALK_AWAY
        return Level.UNSURE
    levels = (level_for_limits(rule, Fraction(number)) for number in answer.numbers)
    return worst_level(levels)


def key_status(key: AnswerKey | None, playbook: Playbook, *, text_sha256: str) -> KeyStatus:
    """The state of one key against its playbook and its contract text."""

    if key is None or not key.answers:
        return KeyStatus.NOT_STARTED
    if key.text_sha256 != text_sha256:
        return KeyStatus.STALE
    answers = {answer.position_id: answer for answer in key.answers}
    every_position_answered = all(
        position.id in answers and is_answered(position, answers[position.id])
        for position in playbook.positions
    )
    if every_position_answered:
        return KeyStatus.DONE
    return KeyStatus.PARTLY
