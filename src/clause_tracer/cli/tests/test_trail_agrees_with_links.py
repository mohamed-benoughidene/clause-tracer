"""The two clause-of-span rules agree, and the trail reaches a label (S8-M5-T4)."""

from decimal import Decimal
from pathlib import Path

import clause_tracer.ingest
from clause_tracer.checking.trail import _clause_of, build_trail
from clause_tracer.cli.starter import load_starter
from clause_tracer.core import (
    CheckedValue,
    Clause,
    ClauseId,
    Document,
    Evidence,
    LabelInput,
    Level,
    LinkMap,
    MatchFound,
    PositionId,
    ReasonCode,
    Span,
    UnreadableSpans,
    label_position,
)
from clause_tracer.ingest import read_file, split_clauses
from clause_tracer.links import clause_of_span, map_links

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"


def _sample() -> tuple[Document, tuple[Clause, ...], LinkMap]:
    document = read_file(SAMPLE_CONTRACT.read_bytes(), name="developer-agreement.txt")
    clauses = split_clauses(document)
    return document, clauses, map_links(document, clauses)


def test_both_clause_of_span_rules_agree() -> None:
    document, clauses, _ = _sample()
    spans = [
        Span(start=clauses[index].span.start + 1, end=clauses[index].span.start + 4)
        for index in range(6)
    ]
    spans += [
        Span(start=clauses[0].span.start, end=clauses[1].span.end),
        Span(start=clauses[1].span.start, end=clauses[2].span.end),
        Span(start=clauses[2].span.start, end=clauses[3].span.end),
        Span(start=len(document.text) + 5, end=len(document.text) + 10),
        Span(start=0, end=0),
        Span(start=clauses[-1].span.start, end=clauses[-1].span.end),
    ]
    assert len(spans) == 12
    for span in spans:
        assert clause_of_span(clauses, span) == _clause_of(clauses, span)


def test_label_input_gets_the_outside_documents() -> None:
    _, clauses, link_map = _sample()
    outside = link_map.outside_documents[0]
    clause = next(
        clause
        for clause in clauses
        if clause.span.start <= outside.evidence.start and outside.evidence.end <= clause.span.end
    )
    sentence = next(
        sentence
        for sentence in clause.sentences
        if sentence.span.start <= outside.evidence.start
        and outside.evidence.end <= sentence.span.end
    )
    position = next(item for item in load_starter().positions if item.id == PositionId("10"))
    trail = build_trail(
        evidence=Evidence(
            clause_id=clause.id,
            sentence_ids=(sentence.id,),
            quote=outside.evidence,
            placed=True,
        ),
        link_map=link_map,
        clauses=clauses,
        subject_of={},
        position_id=position.id,
    )
    assert trail.outside_documents == link_map.outside_documents
    label = label_position(
        LabelInput(
            position=position,
            match=MatchFound(position_id=position.id, clause_ids=(clause.id,)),
            values=(),
            judged=(),
            outside_documents=trail.outside_documents,
        ),
        UnreadableSpans(hidden=(), undecodable=()),
    )
    assert label.level is Level.UNSURE
    assert ReasonCode.UNLOADED_DOCUMENT in label.reasons


def test_a_firm_number_keeps_its_level_and_its_unloaded_document_notice() -> None:
    # S10B-M1-T7: the trail still reaches the outside document, and a firm
    # number keeps its level with the reason as a note.
    _, clauses, link_map = _sample()
    outside = link_map.outside_documents[0]
    clause = next(
        clause
        for clause in clauses
        if clause.span.start <= outside.evidence.start and outside.evidence.end <= clause.span.end
    )
    sentence = next(
        sentence
        for sentence in clause.sentences
        if sentence.span.start <= outside.evidence.start
        and outside.evidence.end <= sentence.span.end
    )
    evidence = Evidence(
        clause_id=clause.id,
        sentence_ids=(sentence.id,),
        quote=outside.evidence,
        placed=True,
    )
    position = next(item for item in load_starter().positions if item.id == PositionId("1"))
    trail = build_trail(
        evidence=evidence,
        link_map=link_map,
        clauses=clauses,
        subject_of={},
        position_id=position.id,
    )
    value = CheckedValue(
        position_id=position.id,
        clause_id=ClauseId(clause.id),
        evidence=evidence,
        raw_value="20 days",
        number=Decimal(20),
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
    label = label_position(
        LabelInput(
            position=position,
            match=MatchFound(position_id=position.id, clause_ids=(clause.id,)),
            values=(value,),
            judged=(),
            outside_documents=trail.outside_documents,
        ),
        UnreadableSpans(hidden=(), undecodable=()),
    )
    assert trail.outside_documents == link_map.outside_documents
    assert label.level is Level.ACCEPTABLE
    assert label.reasons == (ReasonCode.UNLOADED_DOCUMENT,)
