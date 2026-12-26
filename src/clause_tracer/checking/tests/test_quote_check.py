"""The quote check, on its own and against the last check before drawing (S8-M1-T6)."""

from pathlib import Path

import pytest

from clause_tracer.checking import QuoteFailure, QuoteFound, QuoteRefused, check_quote
from clause_tracer.checking.tests.support import evidence_for, one_clause_document
from clause_tracer.core import (
    DrawAllowed,
    DrawFailure,
    DrawRefused,
    Span,
    check_before_drawing,
)
from clause_tracer.core.tests.owner_tables import as_str, load_table

TABLE = Path(__file__).parent / "tables" / "quote_check.toml"

_FAILURE_WHEN_REFUSED = {
    "empty_quote": DrawFailure.EMPTY_QUOTE,
    "not_found": DrawFailure.QUOTE_NOT_FOUND,
    "not_unique": DrawFailure.QUOTE_NOT_UNIQUE,
}


def test_region_limits_the_search() -> None:
    text = "Pay in 30 days. Or later 30 days."
    first_sentence = Span(start=0, end=15)
    result = check_quote(text, first_sentence, "30 days")
    assert isinstance(result, QuoteFound)
    assert result.span == Span(start=7, end=14)
    whole_text = Span(start=0, end=len(text))
    assert check_quote(text, whole_text, "30 days") == QuoteRefused(failure=QuoteFailure.NOT_UNIQUE)


def test_region_past_the_end_raises() -> None:
    with pytest.raises(ValueError, match="region outside text"):
        check_quote("abc", Span(start=0, end=4), "a")


def test_region_with_a_negative_start_raises() -> None:
    with pytest.raises(ValueError, match="region outside text"):
        check_quote("hello world", Span(start=-3, end=5), "hello")


def test_region_that_starts_after_it_ends_raises() -> None:
    with pytest.raises(ValueError, match="region outside text"):
        check_quote("hello world", Span(start=6, end=2), "hello")


def test_found_span_counts_code_points() -> None:
    result = check_quote("💼 pay 30 days", Span(start=0, end=13), "30 days")
    assert isinstance(result, QuoteFound)
    assert result.span == Span(start=6, end=13)


def test_empty_region_finds_nothing() -> None:
    result = check_quote("hello world", Span(start=3, end=3), "hello")
    assert result == QuoteRefused(failure=QuoteFailure.NOT_FOUND)


def test_quote_that_starts_and_ends_with_capital_x_keeps_both_letters() -> None:
    text = "Pay XYZ plus X now."
    result = check_quote(text, Span(start=0, end=len(text)), "XYZ plus X")
    assert result == QuoteFound(span=Span(start=4, end=14))


def test_agrees_with_the_last_check_before_drawing() -> None:
    table = load_table(
        TABLE,
        case_keys=frozenset({"id", "text", "quote", "expected", "found_text"}),
        required=frozenset({"id", "text", "quote", "expected"}),
    )
    for row in table.cases:
        where = f"case {row['id']}"
        text = as_str(row["text"], where)
        quote = as_str(row["quote"], where)
        expected = as_str(row["expected"], where)
        document, clause = one_clause_document(text)
        result = check_quote(text, Span(start=0, end=len(text)), quote)
        if expected == "found":
            assert isinstance(result, QuoteFound), where
            outcome = check_before_drawing(document, clause, evidence_for(result.span), quote)
            assert isinstance(outcome, DrawAllowed), where
        else:
            outcome = check_before_drawing(
                document, clause, evidence_for(Span(start=0, end=1)), quote
            )
            assert isinstance(outcome, DrawRefused), where
            assert outcome.failure == _FAILURE_WHEN_REFUSED[expected], where
