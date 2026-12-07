"""The number reader's owner tables (S8-M1-T7)."""

from pathlib import Path

from clause_tracer.checking import (
    number_is_in_quote,
    parse_amount_text,
    parse_value_text,
)
from clause_tracer.core import ReasonCode
from clause_tracer.core.tests.owner_tables import (
    as_bool,
    as_decimal,
    as_enum_tuple,
    as_str,
    load_table,
)

TABLES = Path(__file__).parent / "tables"


def test_value_table() -> None:
    table = load_table(
        TABLES / "numbers.toml",
        case_keys=frozenset({"id", "raw", "number", "range_high", "unit", "unlimited", "reasons"}),
        required=frozenset({"id", "raw", "reasons"}),
    )
    for row in table.cases:
        where = f"case {row['id']}"
        raw = as_str(row["raw"], where)
        result = parse_value_text(raw)
        expected_number = as_decimal(row["number"], where) if "number" in row else None
        expected_range_high = as_decimal(row["range_high"], where) if "range_high" in row else None
        expected_unit = as_str(row["unit"], where) if "unit" in row else None
        expected_unlimited = as_bool(row["unlimited"], where) if "unlimited" in row else False
        expected_reasons = as_enum_tuple(ReasonCode, row["reasons"], where)
        assert result.number == expected_number, where
        assert result.range_high == expected_range_high, where
        assert result.unit_as_written == expected_unit, where
        assert result.unlimited == expected_unlimited, where
        assert result.reasons == expected_reasons, where


def test_in_quote_table() -> None:
    table = load_table(
        TABLES / "in_quote.toml",
        case_keys=frozenset({"id", "number", "quote", "expected"}),
        required=frozenset({"id", "number", "quote", "expected"}),
    )
    for row in table.cases:
        where = f"case {row['id']}"
        number = as_decimal(row["number"], where)
        quote = as_str(row["quote"], where)
        expected = as_bool(row["expected"], where)
        assert number_is_in_quote(number, quote) == expected, where


def test_amount_table() -> None:
    table = load_table(
        TABLES / "amounts.toml",
        case_keys=frozenset({"id", "raw", "expected"}),
        required=frozenset({"id", "raw"}),
    )
    for row in table.cases:
        where = f"case {row['id']}"
        raw = as_str(row["raw"], where)
        expected = as_decimal(row["expected"], where) if "expected" in row else None
        result = parse_amount_text(raw)
        assert result == expected, where
