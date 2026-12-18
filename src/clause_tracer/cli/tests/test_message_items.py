"""The suggestion lines of the message and the quotes a rewrite must keep (S11-M4-T5)."""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest

from clause_tracer.cli.message_items import message_items, quotes_to_keep, suggestion_wording
from clause_tracer.core import (
    Clause,
    ClauseId,
    Level,
    PositionId,
    PositionType,
    ReviewId,
    Suggestion,
    SuggestionFlag,
    SuggestionState,
    Wording,
    WrittenBy,
)
from clause_tracer.ingest import read_pasted_text, split_clauses
from clause_tracer.outputs import AskItem, AskKind, item_key

SAMPLE = Path(__file__).resolve().parents[2] / "ingest" / "samples" / "developer-agreement.txt"
NOW = datetime(2026, 12, 18, 10, 0)


def _clauses() -> tuple[Clause, ...]:
    return split_clauses(read_pasted_text(SAMPLE.read_text(encoding="utf-8")))


def _number_item() -> AskItem:
    return AskItem(
        position_id=PositionId("p"),
        topic="Payment terms",
        clause_number="2.1",
        level=Level.WALK_AWAY,
        position_type=PositionType.NUMBER,
        preferred_text="30 days or less",
        kind=AskKind.LABEL,
    )


def _words_item() -> AskItem:
    return AskItem(
        position_id=PositionId("w"),
        topic="Liability",
        clause_number="5.4",
        level=Level.WALK_AWAY,
        position_type=PositionType.WORDS,
        preferred_text="At most the fees paid",
        kind=AskKind.LABEL,
    )


def _suggestion() -> Suggestion:
    return Suggestion(
        review_id=ReviewId("review-1"),
        clause_id=ClauseId("2.1"),
        schema_version=1,
        instruction=None,
        after=Wording(text="2.1 Payment is due\nwithin 30 days.\n", written_by=WrittenBy.AI),
        affected=(PositionId("p"),),
        levels=(),
        state=SuggestionState.CHECKED,
        flags=(),
        changed_at=NOW,
    )


def _lines(
    suggestion: Suggestion, *, text_of: Callable[[str], str] | None = None
) -> tuple[AskItem, ...]:
    return message_items(
        label_items=[_number_item(), _words_item()],
        suggestions=[suggestion],
        clauses=_clauses(),
        text_of=text_of if text_of is not None else (lambda text: text),
    )


def _suggestion_line(suggestion: Suggestion) -> AskItem:
    lines = [item for item in _lines(suggestion) if item.kind is AskKind.SUGGESTION]
    assert len(lines) == 1
    return lines[0]


def test_a_checked_suggestion_makes_a_line() -> None:
    line = _suggestion_line(_suggestion())
    number = _number_item()
    assert line.suggestion == "Payment is due within 30 days."
    assert line.clause_id == "2.1"
    assert line.topic == number.topic
    assert line.level == number.level
    assert line.position_type == number.position_type
    assert line.preferred_text == number.preferred_text
    assert line.clause_number == "2.1"


def test_an_unsure_suggestion_makes_no_line() -> None:
    unsure = replace(
        _suggestion(), state=SuggestionState.UNSURE, flags=(SuggestionFlag.SCAN_FAILED,)
    )
    assert not [item for item in _lines(unsure) if item.kind is AskKind.SUGGESTION]


def test_a_not_rechecked_suggestion_makes_no_line() -> None:
    waiting = replace(_suggestion(), state=SuggestionState.NOT_RECHECKED)
    assert not [item for item in _lines(waiting) if item.kind is AskKind.SUGGESTION]


def test_a_suggestion_with_no_affected_position_makes_no_line() -> None:
    empty = replace(_suggestion(), affected=())
    assert not [item for item in _lines(empty) if item.kind is AskKind.SUGGESTION]


def test_a_suggestion_of_an_unknown_clause_raises() -> None:
    with pytest.raises(ValueError):
        _lines(replace(_suggestion(), clause_id=ClauseId("99.9")))


def test_the_text_function_is_applied() -> None:
    line = _suggestion_line(_suggestion())
    assert line.suggestion == "Payment is due within 30 days."
    upper = [item for item in _lines(_suggestion(), text_of=str.upper) if item.suggestion]
    assert upper[0].suggestion == "PAYMENT IS DUE WITHIN 30 DAYS."


def test_suggestion_wording_keeps_a_number_that_is_not_the_clause_number() -> None:
    assert suggestion_wording("Payment is due 2.1 days.", "2.1") == "Payment is due 2.1 days."


def test_quotes_hold_words_and_suggestions() -> None:
    first = _suggestion()
    second = replace(_suggestion(), clause_id=ClauseId("5.4"), affected=(PositionId("w"),))
    items = message_items(
        label_items=[_number_item(), _words_item()],
        suggestions=[first, second],
        clauses=_clauses(),
        text_of=lambda text: text,
    )
    ticked = frozenset(
        {
            item_key(_words_item()),
            item_key(next(item for item in items if item.clause_id == "2.1")),
            item_key(_number_item()),
        }
    )

    def hide(text: str) -> str:
        return f"<{text}>"

    assert quotes_to_keep(items, ticked, hide) == (
        "<At most the fees paid>",
        "<Payment is due within 30 days.>",
    )
