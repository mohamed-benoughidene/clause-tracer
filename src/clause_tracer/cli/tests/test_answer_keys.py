"""The answer key shapes and rules (S10-M1-T2)."""

import dataclasses
import hashlib
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clause_tracer.cli.answer_keys import (
    AnswerKey,
    AnswerKeyError,
    AnswerKind,
    KeyAnswer,
    KeyStatus,
    Quote,
    check_answer,
    derive_level,
    dump_key,
    is_answered,
    key_status,
    load_complete_key,
    load_key,
    rule_sha256,
)
from clause_tracer.cli.playbook_file import LIMIT_PATTERN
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


# --- S10-M1-T3: write and read a key file ---


def _one_number_key(number: str = "60") -> AnswerKey:
    position = _position("1")
    return AnswerKey(
        contract_id="sample",
        text_sha256="abc",
        answers=(
            _answer(
                position,
                kind=AnswerKind.NUMBERS,
                numbers=(Decimal(number),),
                quotes=(Quote(start=0, end=2, text="60"),),
            ),
        ),
    )


def _dump_lines() -> list[str]:
    return dump_key(_one_number_key()).splitlines()


@st.composite
def _keys(draw: st.DrawFn) -> AnswerKey:
    answers = []
    for index in range(draw(st.integers(min_value=0, max_value=3))):
        answers.append(
            KeyAnswer(
                position_id=PositionId(f"p{index}"),
                rule_sha256=draw(st.text()),
                kind=draw(st.none() | st.sampled_from(AnswerKind)),
                numbers=tuple(
                    Decimal(number)
                    for number in draw(
                        st.lists(st.from_regex(LIMIT_PATTERN, fullmatch=True), max_size=3)
                    )
                ),
                no_limit=draw(st.booleans()),
                level=draw(st.none() | st.sampled_from(Level)),
                quotes=tuple(
                    Quote(start=start, end=end, text=text)
                    for start, end, text in draw(
                        st.lists(st.tuples(st.integers(), st.integers(), st.text()), max_size=3)
                    )
                ),
                later=draw(st.booleans()),
            )
        )
    return AnswerKey(
        contract_id=draw(st.text()),
        text_sha256=draw(st.text()),
        answers=tuple(answers),
    )


@given(_keys())
def test_dump_then_load_is_equal(key: AnswerKey) -> None:
    assert load_key(dump_key(key)) == key


def test_quote_with_quote_marks_and_newlines_round_trips() -> None:
    key = _one_number_key()
    answer = dataclasses.replace(
        key.answers[0],
        quotes=(Quote(start=0, end=5, text='a "b"\n\tc'),),
    )
    key = dataclasses.replace(key, answers=(answer,))
    assert load_key(dump_key(key)) == key


def test_each_quote_stays_with_its_answer() -> None:
    first = _position("1")
    second = _position("2")
    key = AnswerKey(
        contract_id="sample",
        text_sha256="abc",
        answers=(
            _answer(
                first,
                kind=AnswerKind.NUMBERS,
                numbers=(Decimal("60"),),
                quotes=(Quote(start=0, end=2, text="first"),),
            ),
            _answer(
                second,
                kind=AnswerKind.NUMBERS,
                numbers=(Decimal("50"),),
                quotes=(Quote(start=3, end=5, text="second"),),
            ),
        ),
    )
    loaded = load_key(dump_key(key))
    assert [answer.quotes[0].text for answer in loaded.answers] == ["first", "second"]


def test_bad_file_cases() -> None:
    lines = _dump_lines()
    good = "\n".join(lines)
    bad_version = good.replace("version = 1", "version = 2", 1)
    unknown_field = good.replace("version = 1", "version = 1\nextra = 1", 1)
    absent_field = good.replace('text_sha256 = "abc"\n', "", 1)
    wrong_type = good.replace("no_limit = false", 'no_limit = "no"', 1)
    bad_number = good.replace('numbers = ["60"]', 'numbers = ["01"]', 1)
    duplicate = good.replace(
        "[[answer]]\n",
        f'[[answer]]\nposition_id = "1"\nrule_sha256 = "{rule_sha256(_position("1"))}"\n'
        'kind = "missing"\nnumbers = []\nno_limit = false\nlater = false\n[[answer]]\n',
        1,
    )
    for data in (
        "version = ",
        bad_version,
        unknown_field,
        absent_field,
        wrong_type,
        bad_number,
        duplicate,
    ):
        with pytest.raises(AnswerKeyError) as raised:
            load_key(data)
        assert raised.value.reason == "bad_file"


def _full_key_text(text: str) -> AnswerKey:
    playbook = load_starter()
    first = _position("1")
    start = text.index("60")
    answers = tuple(
        _answer(
            first,
            kind=AnswerKind.NUMBERS,
            numbers=(Decimal("60"),),
            quotes=(Quote(start=start, end=start + 2, text="60"),),
        )
        if position.id == first.id
        else _answer(position, kind=AnswerKind.MISSING)
        for position in playbook.positions
    )
    return AnswerKey(
        contract_id="sample",
        text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        answers=answers,
    )


def test_load_complete_reasons() -> None:
    text = "Paid in 60 days."
    playbook = load_starter()
    key = _full_key_text(text)
    data = dump_key(key)

    stale_text = dump_key(dataclasses.replace(key, text_sha256="other"))
    unknown = dataclasses.replace(
        key, answers=(dataclasses.replace(key.answers[0], position_id=PositionId("zzz")),)
    )
    stale_rule = dataclasses.replace(
        key,
        answers=(dataclasses.replace(key.answers[0], rule_sha256="0" * 64),),
    )
    not_complete = dataclasses.replace(key, answers=key.answers[:1])

    for bad_data, reason in (
        (stale_text, "stale_text"),
        (dump_key(unknown), "unknown_position"),
        (dump_key(stale_rule), "stale_rule"),
        (dump_key(not_complete), "not_complete"),
    ):
        with pytest.raises(AnswerKeyError) as raised:
            load_complete_key(bad_data, playbook, text=text)
        assert raised.value.reason == reason

    assert load_complete_key(data, playbook, text=text) == key


def test_load_complete_accepts_a_full_key() -> None:
    text = "Paid in 60 days."
    key = _full_key_text(text)
    playbook = load_starter()
    loaded = load_complete_key(dump_key(key), playbook, text=text)
    assert loaded == key
