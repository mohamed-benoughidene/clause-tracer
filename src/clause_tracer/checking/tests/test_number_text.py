"""The number reader's own rules (S8-M1-T7)."""

import ast
from decimal import Decimal
from pathlib import Path

from hypothesis import example, given
from hypothesis import strategies as st

from clause_tracer.checking import (
    find_numbers,
    number_is_in_quote,
    number_text,
    parse_amount_text,
    parse_value_text,
)
from clause_tracer.core import ReasonCode
from clause_tracer.core.tests.owner_tables import load_table

TABLE = Path(__file__).parent / "tables" / "numbers.toml"


@given(number=st.integers(min_value=0, max_value=10_000_000))
@example(number=1_000_000)
@example(number=10_000_000)
@example(number=1_050)
def test_every_whole_number_reads_with_and_without_commas(number: int) -> None:
    assert parse_value_text(f"{number:,} days").number == Decimal(number)
    assert parse_value_text(f"{number} days").number == Decimal(number)


def test_a_reading_never_has_both_a_number_and_a_reason() -> None:
    table = load_table(
        TABLE,
        case_keys=frozenset({"id", "raw", "number", "range_high", "unit", "unlimited", "reasons"}),
        required=frozenset({"id", "raw", "reasons"}),
    )
    for row in table.cases:
        result = parse_value_text(str(row["raw"]))
        has_reason = len(result.reasons) > 0
        assert has_reason == (result.number is None and not result.unlimited), row["id"]


def test_find_numbers_skips_a_number_before_a_large_word() -> None:
    assert not number_is_in_quote(Decimal(1), "within one hundred days")
    assert not number_is_in_quote(Decimal(1), "£1 million")


def test_a_large_number_word_gives_no_number() -> None:
    assert parse_value_text("one hundred days").reasons == (ReasonCode.VAGUE_WORDING,)


def test_a_digit_that_is_not_0_to_9_is_not_read() -> None:
    assert parse_value_text("\u0663\u0660 days").reasons == (ReasonCode.NO_VALUE,)
    assert not number_is_in_quote(Decimal(30), "\uff13\uff10 days")
    assert parse_amount_text("£\u0663\u0660") is None


def test_unlimited_has_no_number() -> None:
    result = parse_value_text("unlimited")
    assert result.number is None
    assert result.unlimited is True


def test_number_word_and_figure_must_agree() -> None:
    assert parse_value_text("thirty (45) days").reasons == (ReasonCode.VAGUE_WORDING,)


def test_find_numbers_gives_both_readings_of_an_ambiguous_figure() -> None:
    assert find_numbers("1.500")[0].readings == (Decimal("1.500"), Decimal("1500"))


def test_a_long_run_of_footnote_marks_does_not_stall() -> None:
    # CodeQL found nested quantifiers in the footnote strip (S8-M1-T7).
    # A run of marks that is not at the end of the text must fail fast.
    marks = "*" * 100 + "²" * 100
    assert parse_value_text(f"30 days {marks} later").number == Decimal(30)


def test_the_reader_has_no_clock() -> None:
    source = Path(number_text.__file__).read_text(encoding="utf-8")
    imported: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module.split(".")[0])
    assert imported.isdisjoint({"time", "signal", "threading", "sched", "asyncio"})
