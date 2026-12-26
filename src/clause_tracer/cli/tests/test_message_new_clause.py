"""A checked new clause replaces the missing line of its position (12d-M3-T4)."""

from dataclasses import replace
from datetime import datetime
from pathlib import Path

import clause_tracer.outputs
from clause_tracer.cli.message_items import message_items, quotes_to_keep
from clause_tracer.core import (
    Clause,
    Level,
    NewClause,
    PositionId,
    PositionType,
    ReviewId,
    SuggestionFlag,
    SuggestionState,
    Wording,
    WrittenBy,
)
from clause_tracer.ingest import read_pasted_text, split_clauses
from clause_tracer.outputs import (
    AskItem,
    AskKind,
    MessageInput,
    Tone,
    build_message,
    default_ticked,
    item_key,
    load_message_templates,
)

SAMPLE = Path(__file__).resolve().parents[2] / "ingest" / "samples" / "developer-agreement.txt"
TEMPLATES = Path(clause_tracer.outputs.__file__).parent / "templates" / "message.toml"
NOW = datetime(2026, 12, 26, 9, 0)
P = PositionId("p")


def _clauses() -> tuple[Clause, ...]:
    return split_clauses(read_pasted_text(SAMPLE.read_text(encoding="utf-8")))


def _missing() -> AskItem:
    return AskItem(
        position_id=P,
        topic="Payment terms",
        level=Level.UNSURE,
        position_type=PositionType.NUMBER,
        preferred_text="30 days",
        kind=AskKind.MISSING,
    )


def _new_clause(state: SuggestionState, text: str = "Payment is due within 30 days.") -> NewClause:
    return NewClause(
        review_id=ReviewId("r1"),
        position_id=P,
        schema_version=1,
        instruction=None,
        after=Wording(text=text, written_by=WrittenBy.AI),
        level=None,
        state=state,
        flags=() if state is SuggestionState.CHECKED else (SuggestionFlag.SCAN_FAILED,),
        changed_at=NOW,
    )


def _items(new_clauses: list[NewClause]) -> tuple[AskItem, ...]:
    return message_items(
        label_items=[_missing()],
        suggestions=[],
        clauses=_clauses(),
        text_of=lambda text: text,
        new_clauses=new_clauses,
    )


def test_a_checked_new_clause_replaces_the_missing_line() -> None:
    items = _items([_new_clause(SuggestionState.CHECKED)])
    assert [item.kind for item in items] == [AskKind.NEW_CLAUSE]
    assert items[0].position_id == P
    assert items[0].suggestion == "Payment is due within 30 days."


def test_an_unsure_new_clause_leaves_the_missing_line() -> None:
    items = _items([_new_clause(SuggestionState.UNSURE)])
    assert [item.kind for item in items] == [AskKind.MISSING]


def test_one_position_gives_one_line() -> None:
    items = _items([_new_clause(SuggestionState.CHECKED)])
    assert len([item for item in items if item.position_id == P]) == 1


def test_the_new_clause_is_keyed_by_its_position_and_ticked() -> None:
    items = _items([_new_clause(SuggestionState.CHECKED)])
    assert item_key(items[0]) == "p::new_clause"
    assert "p::new_clause" in default_ticked(items)


def test_the_line_says_the_contract_does_not_and_quotes_the_clause() -> None:
    items = _items([_new_clause(SuggestionState.CHECKED)])
    message = build_message(
        MessageInput(items=items, ticked=default_ticked(items), tone=Tone.FRIENDLY),
        load_message_templates(TEMPLATES),
    )
    assert (
        "Payment terms: the contract doesn't say. Could we add this clause? "
        "‘Payment is due within 30 days.’" in message.text
    )


def test_a_rewrite_keeps_the_new_clause_as_it_is() -> None:
    items = _items([_new_clause(SuggestionState.CHECKED)])
    quotes = quotes_to_keep(items, frozenset(default_ticked(items)), lambda text: text)
    assert "Payment is due within 30 days." in quotes


def test_a_new_clause_is_ticked_even_when_its_missing_level_is_preferred() -> None:
    preferred = replace(_missing(), level=Level.PREFERRED)
    items = message_items(
        label_items=[preferred],
        suggestions=[],
        clauses=_clauses(),
        text_of=lambda text: text,
        new_clauses=[_new_clause(SuggestionState.CHECKED)],
    )
    assert "p::new_clause" in default_ticked(items)
