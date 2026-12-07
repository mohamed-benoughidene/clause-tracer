"""The start-point list (S8-M1-T8)."""

from pathlib import Path

from clause_tracer.checking import StartPoint, classify_start_point, start_point_reasons
from clause_tracer.core import ReasonCode
from clause_tracer.core.tests.owner_tables import as_str, load_table

TABLE = Path(__file__).parent / "tables" / "start_points.toml"


def test_start_point_table() -> None:
    table = load_table(
        TABLE,
        case_keys=frozenset({"id", "text", "expected"}),
        required=frozenset({"id", "expected"}),
    )
    for row in table.cases:
        where = f"case {row['id']}"
        text = as_str(row["text"], where) if "text" in row else None
        expected = as_str(row["expected"], where)
        assert classify_start_point(text) == StartPoint(expected), where


def test_reasons_follow_the_kind() -> None:
    assert start_point_reasons("invoice date") == ()
    assert start_point_reasons(None) == ()
    assert start_point_reasons("acceptance of the work") == (ReasonCode.OTHER_START_POINT,)
    assert start_point_reasons("receipt of the invoice") == (ReasonCode.OTHER_START_POINT,)


def test_invoice_date_with_an_unlisted_event_is_other() -> None:
    assert classify_start_point("the later of the invoice date and go-live") == StartPoint.OTHER
    assert classify_start_point("30 days before the invoice date") == StartPoint.OTHER
