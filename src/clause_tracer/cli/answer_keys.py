"""The answer key shapes and rules (S10-M1-T2).

A key holds the owner's answers. Code writes and checks the shapes; it
never reads a label from the app (Constitution T11).
"""

import dataclasses
import hashlib
import json
import re
import tomllib
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction

from clause_tracer.cli.playbook_file import LIMIT_PATTERN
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


_LIMIT = re.compile(LIMIT_PATTERN)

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


def _toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


def dump_key(key: AnswerKey) -> str:
    """Write one key as TOML, quote tables after their own answer."""

    lines = [
        "version = 1",
        f"contract_id = {_toml_string(key.contract_id)}",
        f"text_sha256 = {_toml_string(key.text_sha256)}",
    ]
    for answer in key.answers:
        lines.append("[[answer]]")
        lines.append(f"position_id = {_toml_string(answer.position_id)}")
        lines.append(f"rule_sha256 = {_toml_string(answer.rule_sha256)}")
        if answer.kind is not None:
            lines.append(f"kind = {_toml_string(answer.kind.value)}")
        numbers = ", ".join(_toml_string(str(number)) for number in answer.numbers)
        lines.append(f"numbers = [{numbers}]")
        lines.append(f"no_limit = {_toml_bool(answer.no_limit)}")
        if answer.level is not None:
            lines.append(f"level = {_toml_string(answer.level.value)}")
        lines.append(f"later = {_toml_bool(answer.later)}")
        for quote in answer.quotes:
            lines.append("[[answer.quote]]")
            lines.append(f"start = {quote.start}")
            lines.append(f"end = {quote.end}")
            lines.append(f"text = {_toml_string(quote.text)}")
    return "\n".join(lines) + "\n"


def _toml_bool(value: bool) -> str:
    return "true" if value else "false"


def _bad_file() -> AnswerKeyError:
    return AnswerKeyError("bad_file")


def _table(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise _bad_file()
    return value


def _table_list(value: object) -> list[object]:
    if not isinstance(value, list):
        raise _bad_file()
    return value


def _str_field(table: dict[str, object], name: str) -> str:
    value = table.get(name)
    if not isinstance(value, str):
        raise _bad_file()
    return value


def _bool_field(table: dict[str, object], name: str) -> bool:
    value = table.get(name)
    if not isinstance(value, bool):
        raise _bad_file()
    return value


def _int_field(table: dict[str, object], name: str) -> int:
    value = table.get(name)
    if not isinstance(value, int) or isinstance(value, bool):
        raise _bad_file()
    return value


def _check_fields(table: dict[str, object], required: set[str], allowed: set[str]) -> None:
    fields = set(table)
    if not required <= fields or fields - allowed:
        raise _bad_file()


def _kind_field(table: dict[str, object]) -> AnswerKind | None:
    if "kind" not in table:
        return None
    value = table["kind"]
    if not isinstance(value, str):
        raise _bad_file()
    try:
        return AnswerKind(value)
    except ValueError:
        raise _bad_file() from None


def _level_field(table: dict[str, object]) -> Level | None:
    if "level" not in table:
        return None
    value = table["level"]
    if not isinstance(value, str):
        raise _bad_file()
    try:
        return Level(value)
    except ValueError:
        raise _bad_file() from None


def _numbers_field(table: dict[str, object]) -> tuple[Decimal, ...]:
    value = table.get("numbers")
    if not isinstance(value, list):
        raise _bad_file()
    numbers: list[Decimal] = []
    for item in value:
        if not isinstance(item, str) or not _LIMIT.fullmatch(item):
            raise _bad_file()
        numbers.append(Decimal(item))
    return tuple(numbers)


def _quote_from(value: object) -> Quote:
    table = _table(value)
    _check_fields(table, {"start", "end", "text"}, {"start", "end", "text"})
    return Quote(
        start=_int_field(table, "start"),
        end=_int_field(table, "end"),
        text=_str_field(table, "text"),
    )


def _answer_from(value: object) -> KeyAnswer:
    table = _table(value)
    required = {"position_id", "rule_sha256", "numbers", "no_limit", "later"}
    allowed = required | {"kind", "level", "quote"}
    _check_fields(table, required, allowed)
    quotes: tuple[Quote, ...] = ()
    if "quote" in table:
        quotes = tuple(_quote_from(item) for item in _table_list(table["quote"]))
    return KeyAnswer(
        position_id=PositionId(_str_field(table, "position_id")),
        rule_sha256=_str_field(table, "rule_sha256"),
        kind=_kind_field(table),
        numbers=_numbers_field(table),
        no_limit=_bool_field(table, "no_limit"),
        level=_level_field(table),
        quotes=quotes,
        later=_bool_field(table, "later"),
    )


def load_key(data: str) -> AnswerKey:
    """Read one key file, or raise AnswerKeyError with reason bad_file."""

    try:
        plain = tomllib.loads(data)
    except tomllib.TOMLDecodeError:
        raise _bad_file() from None
    required = {"version", "contract_id", "text_sha256"}
    _check_fields(plain, required, required | {"answer"})
    version = _int_field(plain, "version")
    if version != 1:
        raise _bad_file()
    answers: tuple[KeyAnswer, ...] = ()
    if "answer" in plain:
        answers = tuple(_answer_from(item) for item in _table_list(plain["answer"]))
    seen: set[PositionId] = set()
    for answer in answers:
        if answer.position_id in seen:
            raise _bad_file()
        seen.add(answer.position_id)
    return AnswerKey(
        contract_id=_str_field(plain, "contract_id"),
        text_sha256=_str_field(plain, "text_sha256"),
        answers=answers,
    )


def load_complete_key(data: str, playbook: Playbook, *, text: str) -> AnswerKey:
    """Read a key that is complete and still matches the playbook and text."""

    key = load_key(data)
    if key.text_sha256 != hashlib.sha256(text.encode("utf-8")).hexdigest():
        raise AnswerKeyError("stale_text")
    positions = {position.id: position for position in playbook.positions}
    for answer in key.answers:
        if answer.position_id not in positions:
            raise AnswerKeyError("unknown_position")
    for answer in key.answers:
        if answer.rule_sha256 != rule_sha256(positions[answer.position_id]):
            raise AnswerKeyError("stale_rule")
    for answer in key.answers:
        check_answer(positions[answer.position_id], answer, text)
    if key_status(key, playbook, text_sha256=key.text_sha256) is not KeyStatus.DONE:
        raise AnswerKeyError("not_complete")
    return key
