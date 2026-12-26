"""The report shapes (S11-M5-T1)."""

import dataclasses
from datetime import UTC, datetime

import pytest

from clause_tracer.core import (
    CheckDecision,
    Level,
    PositionId,
    ReportInput,
    ReportItem,
    ReportMark,
    ReportPrivateMode,
)


def _item(**changes: object) -> ReportItem:
    fields: dict[str, object] = {
        "position_id": PositionId("pos-1"),
        "topic": "Payment",
        "clause_number": "4.2",
        "level": Level.ACCEPTABLE,
        "pencilled": False,
        "why_by_ai": False,
        "quote": "Payment is due in 30 days.",
        "why": "The limit is 30 days.",
        "decision": None,
        "your_label": None,
        "note": None,
    }
    fields.update(changes)
    return ReportItem(**fields)  # type: ignore[arg-type]


def _report(**changes: object) -> ReportInput:
    fields: dict[str, object] = {
        "review_name": "Acme review",
        "playbook_name": "Starter",
        "playbook_as_of": datetime(2026, 12, 18, 10, 5, tzinfo=UTC),
        "private_mode": ReportPrivateMode.ON,
        "include_notes": False,
        "items": (),
        "missing": (),
        "not_covered": (),
        "suggestions": (),
    }
    fields.update(changes)
    return ReportInput(**fields)  # type: ignore[arg-type]


def test_an_item_builds() -> None:
    item = _item()

    assert item.topic == "Payment"
    assert item.why_by_ai is False


def test_a_changed_decision_needs_a_label() -> None:
    with pytest.raises(ValueError, match="a changed decision needs your_label"):
        _item(decision=CheckDecision.CHANGED)


def test_a_label_without_a_changed_decision_raises() -> None:
    with pytest.raises(ValueError, match="your_label is set only for a changed decision"):
        _item(decision=CheckDecision.LOOKS_RIGHT, your_label=Level.UNSURE)


def test_an_unchecked_item_builds() -> None:
    item = _item(decision=None)

    assert item.decision is None


def test_the_shapes_are_frozen() -> None:
    item = _item()

    with pytest.raises(dataclasses.FrozenInstanceError):
        item.topic = "Another"  # type: ignore[misc]


def test_a_report_with_a_naive_time_raises() -> None:
    with pytest.raises(ValueError, match="datetime must be timezone-aware"):
        _report(playbook_as_of=datetime(2026, 12, 18, 10, 5))


def test_a_mark_builds() -> None:
    mark = ReportMark(position_id=PositionId("pos-1"), start=0, end=5)

    assert mark.position_id == PositionId("pos-1")
    assert (mark.start, mark.end) == (0, 5)


def test_a_mark_with_no_length_raises() -> None:
    with pytest.raises(ValueError, match="a mark needs 0 <= start < end"):
        ReportMark(position_id=PositionId("pos-1"), start=3, end=3)


def test_a_negative_start_raises() -> None:
    with pytest.raises(ValueError, match="a mark needs 0 <= start < end"):
        ReportMark(position_id=PositionId("pos-1"), start=-1, end=3)
