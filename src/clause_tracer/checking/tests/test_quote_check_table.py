"""The quote-check owner table (S8-M1-T6)."""

from pathlib import Path

from clause_tracer.checking import QuoteFailure, QuoteFound, QuoteRefused, check_quote
from clause_tracer.core import Span
from clause_tracer.core.tests.owner_tables import as_str, load_table

TABLE = Path(__file__).parent / "tables" / "quote_check.toml"


def test_quote_table() -> None:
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
        result = check_quote(text, Span(start=0, end=len(text)), quote)
        if expected == "found":
            assert isinstance(result, QuoteFound), where
            found_text = as_str(row["found_text"], where)
            assert text[result.span.start : result.span.end] == found_text, where
        else:
            assert isinstance(result, QuoteRefused), where
            assert result.failure == QuoteFailure(expected), where
