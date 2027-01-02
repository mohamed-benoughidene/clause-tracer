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
    assert start_point_reasons("invoice date", cited_text="") == ()
    assert start_point_reasons(None, cited_text="") == ()
    assert start_point_reasons("acceptance of the work", cited_text="") == (
        ReasonCode.OTHER_START_POINT,
    )


def test_receipt_counts_as_the_invoice_date_only_beside_the_word_invoice() -> None:
    # S1 (2 Jan 2027): the day an invoice is received counts as the invoice date.
    assert start_point_reasons("receipt of the invoice", cited_text="") == ()
    assert (
        start_point_reasons(
            "receipt", cited_text="Payment is due 30 days after receipt of the invoice."
        )
        == ()
    )
    assert start_point_reasons("receipt", cited_text="Payment is due 30 days after receipt.") == (
        ReasonCode.OTHER_START_POINT,
    )


def test_emailing_sending_and_issue_count_beside_the_word_invoice() -> None:
    assert start_point_reasons("the day the invoice is emailed", cited_text="") == ()
    assert start_point_reasons("the date the invoice is sent", cited_text="") == ()
    assert start_point_reasons("issue of the invoice", cited_text="") == ()
    assert start_point_reasons("issue", cited_text="30 days after issue.") == (
        ReasonCode.OTHER_START_POINT,
    )


def test_receipt_of_funds_and_approval_of_the_invoice_stay_unsure() -> None:
    cited = "Payment is due 30 days after receipt of funds for the invoice."
    assert start_point_reasons("receipt of funds", cited_text=cited) == (
        ReasonCode.OTHER_START_POINT,
    )
    assert start_point_reasons("approval of the invoice", cited_text=cited) == (
        ReasonCode.OTHER_START_POINT,
    )


def test_the_new_blocked_words_win_as_other_events() -> None:
    for text in ("receipt of the deliverable", "receipt of services", "work completed"):
        assert classify_start_point(text) is StartPoint.OTHER, text


def test_invoice_date_with_an_unlisted_event_is_other() -> None:
    assert classify_start_point("the later of the invoice date and go-live") == StartPoint.OTHER
    assert classify_start_point("30 days before the invoice date") == StartPoint.OTHER
