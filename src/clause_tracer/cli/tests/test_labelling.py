"""The label inputs of one review (S8-M6-T5)."""

from dataclasses import replace
from decimal import Decimal

import pytest

from clause_tracer.cli.labelling import label_inputs
from clause_tracer.core import (
    CallFailed,
    CheckedValue,
    Clause,
    ClauseId,
    Direction,
    Evidence,
    ExtractionOutcome,
    JudgedLevel,
    JudgeOutcome,
    Level,
    LinkMap,
    MatchFound,
    MatchOutcome,
    NumberRule,
    OutsideDocument,
    Playbook,
    PlaybookId,
    Position,
    PositionId,
    PositionMatch,
    PositionType,
    Sentence,
    SentenceId,
    Span,
    Unit,
)


def _clause(clause_id: str = "c1", start: int = 0, end: int = 10) -> Clause:
    return Clause(
        id=ClauseId(clause_id),
        number="1",
        heading=None,
        level=1,
        parent_id=None,
        span=Span(start=start, end=end),
        numbering_source="test",
        sentences=(Sentence(id=SentenceId(f"{clause_id}.s1"), span=Span(start=start, end=end)),),
    )


def _position(position_id: str) -> Position:
    return Position(
        id=PositionId(position_id),
        topic=f"Topic {position_id}",
        type=PositionType.NUMBER,
        rule=NumberRule(
            unit=Unit.DAYS,
            direction=Direction.LOWER_IS_BETTER,
            preferred_limit=Decimal(15),
            acceptable_limit=Decimal(30),
        ),
        missing_level=Level.UNSURE,
        why_note=None,
    )


def _playbook(*positions: Position) -> Playbook:
    return Playbook(
        id=PlaybookId("playbook-1"),
        schema_version=1,
        name="Test",
        side="service provider",
        customer_id=None,
        positions=positions,
        starter=False,
    )


def _matches(*position_ids: str) -> MatchOutcome:
    return MatchOutcome(
        matches=tuple(
            PositionMatch(
                position_id=PositionId(position_id),
                result=MatchFound(
                    position_id=PositionId(position_id),
                    clause_ids=(ClauseId("c1"),),
                ),
            )
            for position_id in position_ids
        ),
        governing_law=(),
        dropped_ids=0,
    )


def _empty() -> tuple[LinkMap, ExtractionOutcome, JudgeOutcome]:
    return (
        LinkMap(
            references=(),
            terms=(),
            overrides=(),
            outside_documents=(),
            undefined_terms=(),
        ),
        ExtractionOutcome(
            values=(),
            failed_positions=(),
            dropped_ids=0,
            governing_laws=(),
            unconfirmed_law_clauses=(),
        ),
        JudgeOutcome(judged=(), failed_positions=(), dropped_ids=0),
    )


def test_one_input_for_every_position_in_playbook_order() -> None:
    link_map, extraction, judged = _empty()
    inputs = label_inputs(
        playbook=_playbook(_position("p1"), _position("p2")),
        matches=_matches("p1", "p2"),
        extraction=extraction,
        judged=judged,
        link_map=link_map,
        clauses=(_clause(),),
    )
    assert [item.position.id for item in inputs] == [PositionId("p1"), PositionId("p2")]


def test_a_failed_extraction_gives_a_failed_match_input() -> None:
    link_map, extraction, judged = _empty()
    failed = ExtractionOutcome(
        values=(),
        failed_positions=(PositionId("p1"),),
        dropped_ids=0,
        governing_laws=(),
        unconfirmed_law_clauses=(),
    )
    inputs = label_inputs(
        playbook=_playbook(_position("p1")),
        matches=_matches("p1"),
        extraction=failed,
        judged=judged,
        link_map=link_map,
        clauses=(_clause(),),
    )
    assert inputs[0].match == CallFailed(code="reply_broken_twice")


def test_outside_documents_come_from_the_evidence_trail() -> None:
    outside = OutsideDocument(name="Master Agreement", evidence=Span(start=3, end=5))
    link_map = LinkMap(
        references=(),
        terms=(),
        overrides=(),
        outside_documents=(outside,),
        undefined_terms=(),
    )
    value = CheckedValue(
        position_id=PositionId("p1"),
        clause_id=ClauseId("c1"),
        evidence=Evidence(
            clause_id=ClauseId("c1"),
            sentence_ids=(SentenceId("c1.s1"),),
            quote=Span(start=2, end=6),
            placed=True,
        ),
        raw_value="30 days",
        number=Decimal(30),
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
    extraction = ExtractionOutcome(
        values=(value,),
        failed_positions=(),
        dropped_ids=0,
        governing_laws=(),
        unconfirmed_law_clauses=(),
    )
    inputs = label_inputs(
        playbook=_playbook(_position("p1")),
        matches=_matches("p1"),
        extraction=extraction,
        judged=JudgeOutcome(judged=(), failed_positions=(), dropped_ids=0),
        link_map=link_map,
        clauses=(_clause(),),
    )
    assert inputs[0].outside_documents == (outside,)


@pytest.mark.parametrize("document_at", [Span(start=3, end=5), Span(start=13, end=15)])
def test_a_judged_level_checks_the_named_clause_and_the_clause_of_its_quote(
    document_at: Span,
) -> None:
    """The quote can stand in another clause than the one that sets the level (S10B-M4-T2)."""

    outside = OutsideDocument(name="Master Agreement", evidence=document_at)
    link_map, extraction, _ = _empty()
    judged = JudgedLevel(
        position_id=PositionId("p1"),
        clause_id=ClauseId("c1"),
        evidence=Evidence(
            clause_id=ClauseId("c2"),
            sentence_ids=(SentenceId("c2.s1"),),
            quote=Span(start=11, end=16),
            placed=True,
        ),
        level=Level.ACCEPTABLE,
    )
    inputs = label_inputs(
        playbook=_playbook(_position("p1")),
        matches=_matches("p1"),
        extraction=extraction,
        judged=JudgeOutcome(judged=(judged,), failed_positions=(), dropped_ids=0),
        link_map=replace(link_map, outside_documents=(outside,)),
        clauses=(_clause(), _clause("c2", start=10, end=20)),
    )
    assert inputs[0].outside_documents == (outside,)
