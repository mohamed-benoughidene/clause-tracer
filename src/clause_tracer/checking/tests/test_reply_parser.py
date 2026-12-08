"""Tests of the strict reply parser (S8-M2-T2)."""

from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, ConfigDict

from clause_tracer.checking.reply_parser import (
    ReplyParsed,
    ReplyProblem,
    ReplyRefused,
    parse_reply,
)


class Sample(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    count: str


def test_good_reply_parses() -> None:
    result = parse_reply(Sample, '{"name": "a", "count": "1"}')
    assert result == ReplyParsed(value=Sample(name="a", count="1"))


def test_empty_and_blank_give_empty() -> None:
    assert parse_reply(Sample, "") == ReplyRefused(problem=ReplyProblem.EMPTY)
    assert parse_reply(Sample, " \n\t ") == ReplyRefused(problem=ReplyProblem.EMPTY)


def test_text_before_the_json_is_not_json() -> None:
    result = parse_reply(Sample, 'Here is the reply: {"name": "a", "count": "1"}')
    assert result == ReplyRefused(problem=ReplyProblem.NOT_JSON)


def test_duplicate_key_is_refused() -> None:
    result = parse_reply(Sample, '{"name":"a","name":"b","count":"1"}')
    assert result == ReplyRefused(problem=ReplyProblem.DUPLICATE_KEY)


def test_nan_is_refused() -> None:
    result = parse_reply(Sample, '{"name":"a","count":NaN}')
    assert result == ReplyRefused(problem=ReplyProblem.NOT_A_NUMBER)


class WithInt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    count: str
    n: int


class WithFloat(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    count: str
    n: float


def test_huge_integer_is_refused() -> None:
    result = parse_reply(WithInt, '{"name":"a","count":"1","n":' + "9" * 5000 + "}")
    assert result == ReplyRefused(problem=ReplyProblem.NOT_A_NUMBER)


def test_a_number_of_100_digits_is_still_read() -> None:
    result = parse_reply(WithInt, '{"name":"a","count":"1","n":' + "9" * 100 + "}")
    assert result == ReplyParsed(value=WithInt(name="a", count="1", n=int("9" * 100)))


def test_infinity_written_as_an_exponent_is_refused() -> None:
    result = parse_reply(WithFloat, '{"name":"a","count":"1","n":1e999}')
    assert result == ReplyRefused(problem=ReplyProblem.NOT_A_NUMBER)


def test_lone_surrogate_is_refused() -> None:
    result = parse_reply(Sample, '{"name":"\\ud800","count":"1"}')
    assert result == ReplyRefused(problem=ReplyProblem.NOT_A_NUMBER)


def test_extra_key_is_wrong_shape() -> None:
    result = parse_reply(Sample, '{"name":"a","count":"1","extra":"x"}')
    assert result == ReplyRefused(problem=ReplyProblem.WRONG_SHAPE)


def test_number_for_a_string_field_is_wrong_shape() -> None:
    result = parse_reply(Sample, '{"name":"a","count":1}')
    assert result == ReplyRefused(problem=ReplyProblem.WRONG_SHAPE)


def test_missing_key_is_wrong_shape() -> None:
    result = parse_reply(Sample, '{"name":"a"}')
    assert result == ReplyRefused(problem=ReplyProblem.WRONG_SHAPE)


@given(st.text())
def test_never_raises(text: str) -> None:
    result = parse_reply(Sample, text)
    assert isinstance(result, (ReplyParsed, ReplyRefused))
