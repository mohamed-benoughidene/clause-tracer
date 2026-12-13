"""The value that gives a label is the one every reader shows (S9-M3-T6).

Two values sit in two clauses: 10 days in clause 1 and 90 days in clause 2.
The limit is 45 days, so the label is a walk-away and the 90 days gave it.
Each of the four readers must name the 90 days and clause 2, not the first
value in the list.
"""

import dataclasses
from decimal import Decimal

from clause_tracer.checking.panel import TEMPLATES_PATH, build_panel, load_templates
from clause_tracer.checking.tests.support import one_clause_document
from clause_tracer.cli.ask_items import ask_items
from clause_tracer.cli.pipeline import _evidence_quote, _quote_evidence
from clause_tracer.core import (
    CheckedValue,
    Clause,
    ClauseId,
    Direction,
    Document,
    Evidence,
    LabelInput,
    Level,
    MatchFound,
    NumberRule,
    PanelPart,
    Position,
    PositionId,
    PositionType,
    SentenceId,
    Span,
    Unit,
    UnreadableSpans,
    clauses_deciding_first,
    label_position,
    values_deciding_first,
)

TEXT = "1. Pay in 10 days. 2. Pay in 90 days."
NO_HIDDEN = UnreadableSpans(hidden=(), undecodable=())
POSITION = Position(
    id=PositionId("p1"),
    topic="Payment terms",
    type=PositionType.NUMBER,
    rule=NumberRule(
        unit=Unit.DAYS,
        direction=Direction.LOWER_IS_BETTER,
        preferred_limit=Decimal(15),
        acceptable_limit=Decimal(45),
    ),
    missing_level=Level.UNSURE,
    why_note=None,
)


def _clause(clause_id: str, number: str, start: int, end: int) -> Clause:
    return Clause(
        id=ClauseId(clause_id),
        number=number,
        heading=None,
        level=1,
        parent_id=None,
        span=Span(start=start, end=end),
        numbering_source="numbers",
        sentences=(),
    )


CLAUSES = (_clause("c1", "1", 0, 18), _clause("c2", "2", 19, 37))


def _value(clause_id: str, number: int, start: int, end: int) -> CheckedValue:
    return CheckedValue(
        position_id=POSITION.id,
        clause_id=ClauseId(clause_id),
        evidence=Evidence(
            clause_id=ClauseId(clause_id),
            sentence_ids=(SentenceId(f"{clause_id}.s1"),),
            quote=Span(start=start, end=end),
            placed=True,
        ),
        raw_value=f"{number} days",
        number=Decimal(number),
        range_high=None,
        unit_as_written="days",
        start_point_as_written=None,
        answer=None,
        condition=None,
        vague=False,
        amount=None,
        total=None,
        reasons=(),
    )


SHORT = _value("c1", 10, 10, 17)
LATE = _value("c2", 90, 29, 36)
ITEM = LabelInput(
    position=POSITION,
    match=MatchFound(position_id=POSITION.id, clause_ids=(ClauseId("c1"), ClauseId("c2"))),
    values=(SHORT, LATE),
    judged=(),
    outside_documents=(),
)


def _document() -> Document:
    return one_clause_document(TEXT)[0]


def test_the_label_is_a_walk_away_and_its_first_evidence_is_the_late_value() -> None:
    label = label_position(ITEM, NO_HIDDEN)
    assert label.level is Level.WALK_AWAY
    assert label.evidence[0] == LATE.evidence


def test_the_checklist_names_the_clause_of_the_deciding_value() -> None:
    label = label_position(ITEM, NO_HIDDEN)
    items = ask_items(inputs=(ITEM,), labels=(label,), clauses=CLAUSES)
    assert items[0].clause_number == "2"


def test_the_quote_of_the_text_step_is_the_deciding_quote() -> None:
    label = label_position(ITEM, NO_HIDDEN)
    values = values_deciding_first(ITEM, NO_HIDDEN)
    assert _evidence_quote(_document(), label, values) == "90 days"


def test_the_quote_falls_back_to_the_first_deciding_value_without_evidence() -> None:
    label = label_position(ITEM, NO_HIDDEN)
    bare = type(label)(
        position_id=label.position_id,
        level=label.level,
        reasons=label.reasons,
        evidence=(),
        written_by=label.written_by,
    )
    values = values_deciding_first(ITEM, NO_HIDDEN)
    assert _evidence_quote(_document(), bare, values) == "90 days"


def test_the_panel_shows_the_deciding_value_and_clause() -> None:
    label = label_position(ITEM, NO_HIDDEN)
    values = values_deciding_first(ITEM, NO_HIDDEN)
    panel = build_panel(
        position=POSITION,
        label=label,
        values=values,
        match=ITEM.match,
        templates=load_templates(TEMPLATES_PATH),
        snapshot_is_starter=False,
        clause_numbers={clause.id: clause.number for clause in CLAUSES},
        clause_headings={clause.id: None for clause in CLAUSES},
    )
    text = " ".join(part.text for part in panel.parts if part.part is not PanelPart.QUESTION)
    assert "90" in text
    assert "10 days" not in text
    assert "clause 2" in text
    assert "clause 1" not in text


def test_the_clause_ids_of_the_text_step_put_the_deciding_clause_first() -> None:
    values = values_deciding_first(ITEM, NO_HIDDEN)
    assert clauses_deciding_first((ClauseId("c1"), ClauseId("c2")), values[0].clause_id) == (
        ClauseId("c2"),
        ClauseId("c1"),
    )


def test_the_quote_and_its_clause_come_from_the_same_evidence() -> None:
    label = label_position(ITEM, NO_HIDDEN)
    bare = type(label)(
        position_id=label.position_id,
        level=label.level,
        reasons=label.reasons,
        evidence=(),
        written_by=label.written_by,
    )
    values = (dataclasses.replace(LATE, evidence=None), SHORT)

    evidence = _quote_evidence(bare, values)

    assert evidence is not None
    assert evidence.clause_id == ClauseId("c1")
