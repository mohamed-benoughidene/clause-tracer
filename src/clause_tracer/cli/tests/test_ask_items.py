"""Tests for the checklist items built from the labels (S8-M7-T2b, Spec 4.7).

The items are built from small hand-made inputs, so each test states the one
fact it checks.
"""

from decimal import Decimal

from clause_tracer.cli.ask_items import ask_items
from clause_tracer.core import (
    Clause,
    ClauseId,
    Direction,
    Evidence,
    LabelInput,
    Level,
    MatchFound,
    NothingFound,
    NumberRule,
    OutsideDocument,
    Position,
    PositionId,
    PositionType,
    SentenceId,
    Span,
    ToolLabel,
    Unit,
    WordsRule,
    WrittenBy,
    YesNoRule,
)
from clause_tracer.outputs.message import AskKind

CLAUSE_91 = Clause(
    id=ClauseId("c91"),
    number="9.1",
    heading=None,
    level=2,
    parent_id=None,
    span=Span(start=0, end=40),
    numbering_source="numbers",
    sentences=(),
)
CLAUSE_143 = Clause(
    id=ClauseId("c143"),
    number="14.3",
    heading=None,
    level=2,
    parent_id=None,
    span=Span(start=41, end=90),
    numbering_source="numbers",
    sentences=(),
)
CLAUSE_HEADING_ONLY = Clause(
    id=ClauseId("c-heading"),
    number=None,
    heading="Notices",
    level=1,
    parent_id=None,
    span=Span(start=91, end=120),
    numbering_source="headings",
    sentences=(),
)


def _evidence(clause: Clause) -> Evidence:
    return Evidence(
        clause_id=clause.id,
        sentence_ids=(SentenceId(f"{clause.id}.s1"),),
        quote=Span(start=clause.span.start, end=clause.span.start + 5),
        placed=True,
    )


def _number_position(
    position_id: str,
    *,
    direction: Direction = Direction.LOWER_IS_BETTER,
    preferred_limit: str = "15",
    unit: Unit = Unit.DAYS,
) -> Position:
    return Position(
        id=PositionId(position_id),
        topic="Payment term",
        type=PositionType.NUMBER,
        rule=NumberRule(
            unit=unit,
            direction=direction,
            preferred_limit=Decimal(preferred_limit),
            acceptable_limit=Decimal("30"),
        ),
        missing_level=Level.WALK_AWAY,
        why_note=None,
    )


def _yes_no_position(position_id: str, *, yes_level: Level, no_level: Level) -> Position:
    return Position(
        id=PositionId(position_id),
        topic="Liability cap",
        type=PositionType.YES_NO,
        rule=YesNoRule(question="Is there a cap?", yes_level=yes_level, no_level=no_level),
        missing_level=no_level,
        why_note=None,
    )


def _words_position(position_id: str) -> Position:
    return Position(
        id=PositionId(position_id),
        topic="Governing law",
        type=PositionType.WORDS,
        rule=WordsRule(
            preferred="England and Wales.",
            acceptable="Another law that is named.",
            walk_away="A law that is not named.",
        ),
        missing_level=Level.WALK_AWAY,
        why_note=None,
    )


def _label(position: Position, level: Level, *clauses: Clause) -> ToolLabel:
    return ToolLabel(
        position_id=position.id,
        level=level,
        reasons=(),
        evidence=tuple(_evidence(clause) for clause in clauses),
        written_by=WrittenBy.CODE,
    )


def _found(
    position: Position, *clauses: Clause, outside: tuple[OutsideDocument, ...] = ()
) -> LabelInput:
    return LabelInput(
        position=position,
        match=MatchFound(position_id=position.id, clause_ids=tuple(c.id for c in clauses)),
        values=(),
        judged=(),
        outside_documents=outside,
    )


def test_one_item_per_position_in_playbook_order() -> None:
    first = _number_position("p1")
    second = _yes_no_position("p2", yes_level=Level.PREFERRED, no_level=Level.WALK_AWAY)
    third = _words_position("p3")
    inputs = tuple(_found(position, CLAUSE_91) for position in (first, second, third))
    labels = (
        _label(first, Level.WALK_AWAY, CLAUSE_91),
        _label(second, Level.PREFERRED, CLAUSE_91),
        _label(third, Level.ACCEPTABLE, CLAUSE_91),
    )

    items = ask_items(inputs=inputs, labels=labels, clauses=(CLAUSE_91,))

    assert [item.position_id for item in items] == [
        PositionId("p1"),
        PositionId("p2"),
        PositionId("p3"),
    ]
    assert all(item.kind is AskKind.LABEL for item in items)


def test_a_nothing_found_position_is_a_missing_item() -> None:
    position = _number_position("p1")
    label_input = LabelInput(
        position=position,
        match=NothingFound(position_id=position.id, searches=("payment",)),
        values=(),
        judged=(),
        outside_documents=(),
    )
    label = ToolLabel(
        position_id=position.id,
        level=Level.WALK_AWAY,
        reasons=(),
        evidence=(),
        written_by=WrittenBy.CODE,
    )

    (item,) = ask_items(inputs=(label_input,), labels=(label,), clauses=())

    assert item.kind is AskKind.MISSING
    assert item.level is Level.WALK_AWAY
    assert item.clause_number is None


def test_an_outside_document_gives_an_unloaded_document_item_with_its_name() -> None:
    position = _number_position("p1")
    outside = OutsideDocument(name="Schedule B", evidence=Span(start=0, end=5))
    label_input = _found(position, CLAUSE_91, outside=(outside,))
    label = _label(position, Level.UNSURE, CLAUSE_91)

    label_item, document_item = ask_items(
        inputs=(label_input,), labels=(label,), clauses=(CLAUSE_91,)
    )

    assert label_item.kind is AskKind.LABEL
    assert label_item.document is None
    assert document_item.kind is AskKind.UNLOADED_DOCUMENT
    assert document_item.document == "Schedule B"
    assert document_item.position_id == PositionId("p1")
    assert document_item.topic == "Payment term"


def test_the_unloaded_document_item_stays_on_a_firm_label() -> None:
    # S10B-M1-T7: a firm number keeps its level, and the checklist still names the document.
    position = _number_position("p1")
    outside = OutsideDocument(name="Schedule B", evidence=Span(start=0, end=5))
    label_input = _found(position, CLAUSE_91, outside=(outside,))
    label = _label(position, Level.ACCEPTABLE, CLAUSE_91)

    label_item, document_item = ask_items(
        inputs=(label_input,), labels=(label,), clauses=(CLAUSE_91,)
    )

    assert label_item.level is Level.ACCEPTABLE
    assert document_item.kind is AskKind.UNLOADED_DOCUMENT
    assert document_item.document == "Schedule B"


def test_clause_number_comes_from_the_first_evidence_and_is_none_without_one() -> None:
    with_two = _number_position("p1")
    without = _number_position("p2")
    heading = _number_position("p3")
    inputs = (
        _found(with_two, CLAUSE_91, CLAUSE_143),
        _found(without, CLAUSE_91),
        _found(heading, CLAUSE_HEADING_ONLY),
    )
    labels = (
        _label(with_two, Level.WALK_AWAY, CLAUSE_91, CLAUSE_143),
        ToolLabel(
            position_id=without.id,
            level=Level.UNSURE,
            reasons=(),
            evidence=(),
            written_by=WrittenBy.CODE,
        ),
        _label(heading, Level.ACCEPTABLE, CLAUSE_HEADING_ONLY),
    )

    items = ask_items(
        inputs=inputs,
        labels=labels,
        clauses=(CLAUSE_91, CLAUSE_143, CLAUSE_HEADING_ONLY),
    )

    assert items[0].clause_number == "9.1"
    assert items[1].clause_number is None
    assert items[2].clause_number is None


def test_preferred_text_for_each_position_type() -> None:
    lower = _number_position("n1", preferred_limit="15")
    higher = _number_position(
        "n2", direction=Direction.HIGHER_IS_BETTER, preferred_limit="50", unit=Unit.PERCENT
    )
    zero = _number_position("n3", preferred_limit="0", unit=Unit.MONTHS)
    yes_better = _yes_no_position("y1", yes_level=Level.PREFERRED, no_level=Level.WALK_AWAY)
    no_better = _yes_no_position("y2", yes_level=Level.WALK_AWAY, no_level=Level.PREFERRED)
    equal = _yes_no_position("y3", yes_level=Level.ACCEPTABLE, no_level=Level.ACCEPTABLE)
    words = _words_position("w1")
    positions = (lower, higher, zero, yes_better, no_better, equal, words)
    inputs = tuple(_found(position, CLAUSE_91) for position in positions)
    labels = tuple(_label(position, Level.ACCEPTABLE, CLAUSE_91) for position in positions)

    items = ask_items(inputs=inputs, labels=labels, clauses=(CLAUSE_91,))
    texts = {item.position_id: item.preferred_text for item in items}

    assert texts[PositionId("n1")] == "15 days or less"
    assert texts[PositionId("n2")] == "50 percent or more"
    assert texts[PositionId("n3")] == "0 months"
    assert texts[PositionId("y1")] == "yes"
    assert texts[PositionId("y2")] == "no"
    assert texts[PositionId("y3")] is None
    assert texts[PositionId("w1")] == "England and Wales."


def test_no_item_holds_contract_text_or_a_placeholder() -> None:
    position = _number_position("p1")
    outside = OutsideDocument(name="Schedule B", evidence=Span(start=0, end=5))
    inputs = (_found(position, CLAUSE_91, outside=(outside,)),)
    labels = (_label(position, Level.WALK_AWAY, CLAUSE_91),)

    items = ask_items(inputs=inputs, labels=labels, clauses=(CLAUSE_91,))

    for item in items:
        for text in (item.topic, item.preferred_text, item.document, item.clause_number):
            if text is not None:
                assert "[" not in text
                assert "]" not in text
