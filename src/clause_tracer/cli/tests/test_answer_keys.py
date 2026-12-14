"""The answer key shapes and rules (S10-M1-T2)."""

import dataclasses
from decimal import Decimal
from typing import Any

import pytest

from clause_tracer.cli.answer_keys import (
    AnswerKey,
    AnswerKeyError,
    AnswerKind,
    KeyAnswer,
    KeyStatus,
    Quote,
    check_answer,
    derive_level,
    is_answered,
    key_status,
    rule_sha256,
)
from clause_tracer.cli.starter import load_starter
from clause_tracer.core import (
    CheckedValue,
    ClauseId,
    Evidence,
    Level,
    NumberRule,
    Position,
    PositionId,
    SentenceId,
    Span,
    UnreadableSpans,
    number_verdicts,
)

TEXT = "Invoices are paid within 60 days."


def _position(number: str) -> Position:
    playbook = load_starter()
    return next(position for position in playbook.positions if position.id == number)


def _answer(position: Position, **changes: Any) -> KeyAnswer:
    answer = KeyAnswer(
        position_id=position.id,
        rule_sha256=rule_sha256(position),
        kind=None,
        numbers=(),
        no_limit=False,
        level=None,
        quotes=(),
        later=False,
    )
    return dataclasses.replace(answer, **changes)


def _unlimited(rule: NumberRule, position: Position) -> Level:
    clause_id = ClauseId("c1")
    value = CheckedValue(
        position_id=position.id,
        clause_id=clause_id,
        evidence=Evidence(
            clause_id=clause_id,
            sentence_ids=(SentenceId("s1"),),
            quote=Span(start=0, end=2),
            placed=True,
        ),
        raw_value=None,
        number=None,
        range_high=None,
        unit_as_written=None,
        start_point_as_written=None,
        answer=None,
        condition=None,
        vague=False,
        amount=None,
        total=None,
        reasons=(),
        unlimited=True,
    )
    verdicts = number_verdicts(rule, value, UnreadableSpans(hidden=(), undecodable=()))
    return verdicts[0].level


def test_check_answer_reasons() -> None:
    position = _position("1")
    start = TEXT.index("60")
    quote = Quote(start=start, end=start + 2, text="60")

    wrong_position = _answer(position, position_id=PositionId("2"))
    wrong_kind = _answer(position, kind=AnswerKind.LEVEL, level=Level.PREFERRED)
    bad_numbers = _answer(position, kind=AnswerKind.NUMBERS)
    bad_level = _answer(_position("10"), kind=AnswerKind.LEVEL)
    bad_quote = _answer(position, quotes=(Quote(start=start, end=start + 1, text="60"),))
    with_missing = _answer(position, kind=AnswerKind.MISSING, quotes=(quote,))

    cases = (
        (wrong_position, position, "wrong_position"),
        (wrong_kind, position, "wrong_kind"),
        (bad_numbers, position, "bad_numbers"),
        (bad_level, _position("10"), "bad_level"),
        (bad_quote, position, "bad_quote"),
        (with_missing, position, "quote_with_missing"),
    )
    for answer, checked, reason in cases:
        with pytest.raises(AnswerKeyError) as raised:
            check_answer(checked, answer, TEXT)
        assert raised.value.reason == reason


def test_missing_takes_missing_level() -> None:
    first = _position("1")
    second = _position("2")
    assert derive_level(first, _answer(first, kind=AnswerKind.MISSING)) is Level.UNSURE
    assert derive_level(second, _answer(second, kind=AnswerKind.MISSING)) is Level.WALK_AWAY


def test_yes_and_no_levels() -> None:
    position = _position("3")
    assert derive_level(position, _answer(position, kind=AnswerKind.YES)) is Level.PREFERRED
    assert derive_level(position, _answer(position, kind=AnswerKind.NO)) is Level.ACCEPTABLE


def test_numbers_use_the_limits() -> None:
    position = _position("1")
    for number, level in (
        (Decimal("15"), Level.PREFERRED),
        (Decimal("30"), Level.ACCEPTABLE),
        (Decimal("31"), Level.WALK_AWAY),
    ):
        answer = _answer(position, kind=AnswerKind.NUMBERS, numbers=(number,))
        assert derive_level(position, answer) is level


def test_two_numbers_take_the_worst() -> None:
    position = _position("9")
    answer = _answer(position, kind=AnswerKind.NUMBERS, numbers=(Decimal("6"), Decimal("12")))
    assert derive_level(position, answer) is Level.WALK_AWAY


def test_no_limit_agrees_with_core() -> None:
    lower = _position("5")
    higher = _position("2")
    lower_answer = _answer(lower, kind=AnswerKind.NUMBERS, no_limit=True)
    higher_answer = _answer(higher, kind=AnswerKind.NUMBERS, no_limit=True)

    assert derive_level(lower, lower_answer) is Level.WALK_AWAY
    assert derive_level(higher, higher_answer) is Level.UNSURE
    assert isinstance(lower.rule, NumberRule)
    assert isinstance(higher.rule, NumberRule)
    assert derive_level(lower, lower_answer) is _unlimited(lower.rule, lower)
    assert derive_level(higher, higher_answer) is _unlimited(higher.rule, higher)


def test_unclear_is_unsure() -> None:
    position = _position("1")
    assert derive_level(position, _answer(position, kind=AnswerKind.UNCLEAR)) is Level.UNSURE


def _full_key(playbook_positions: tuple[Position, ...]) -> AnswerKey:
    return AnswerKey(
        contract_id="sample",
        text_sha256="text-hash",
        answers=tuple(
            _answer(position, kind=AnswerKind.MISSING) for position in playbook_positions
        ),
    )


def test_status_not_started_partly_done_stale() -> None:
    playbook = load_starter()
    positions = playbook.positions
    full = _full_key(positions)
    partly = dataclasses.replace(full, answers=full.answers[:1])

    assert key_status(None, playbook, text_sha256="text-hash") is KeyStatus.NOT_STARTED
    assert (
        key_status(dataclasses.replace(full, answers=()), playbook, text_sha256="text-hash")
        is KeyStatus.NOT_STARTED
    )
    assert key_status(partly, playbook, text_sha256="text-hash") is KeyStatus.PARTLY
    assert key_status(full, playbook, text_sha256="text-hash") is KeyStatus.DONE
    assert key_status(full, playbook, text_sha256="other") is KeyStatus.STALE


def test_later_is_not_done() -> None:
    position = _position("1")
    answer = _answer(position, kind=AnswerKind.MISSING, later=True)
    assert is_answered(position, answer) is False


def test_answer_without_quote_is_not_done() -> None:
    position = _position("1")
    answer = _answer(position, kind=AnswerKind.NUMBERS, numbers=(Decimal("60"),))
    assert is_answered(position, answer) is False


def test_changed_rule_is_not_done() -> None:
    position = _position("1")
    assert isinstance(position.rule, NumberRule)
    changed_rule = dataclasses.replace(position.rule, preferred_limit=Decimal("10"))
    changed = dataclasses.replace(position, rule=changed_rule)
    answer = _answer(changed, kind=AnswerKind.NUMBERS, numbers=(Decimal("60"),))
    assert is_answered(position, answer) is False


def test_new_topic_keeps_the_answer() -> None:
    position = _position("1")
    answer = _answer(position, kind=AnswerKind.MISSING)
    changed = dataclasses.replace(position, topic="Another topic")
    assert is_answered(changed, answer) is True


def test_error_message_holds_no_text() -> None:
    error = AnswerKeyError("wrong_position")
    assert error.reason == "wrong_position"
    assert str(error) == "answer key: wrong_position"
    assert TEXT not in str(error)
