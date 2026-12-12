"""The extraction shapes round-trip through the store's codec (S8-M5-T3).

This is an integration test: it joins `core` shapes with `adapters`.
It lives in the top-level `tests/` folder because pipeline modules never
import adapters (the same rule as `test_match_shapes_store.py`).
"""

from decimal import Decimal

from clause_tracer.adapters.storage.codec import decode, encode
from clause_tracer.core import (
    Answer,
    CheckedValue,
    ClauseId,
    Evidence,
    ExtractionOutcome,
    GoverningLaw,
    PositionId,
    ReasonCode,
    SentenceId,
    Span,
)


def _outcome() -> ExtractionOutcome:
    clause_id = ClauseId("c1")
    evidence = Evidence(
        clause_id=clause_id,
        sentence_ids=(SentenceId("c1.s1"),),
        quote=Span(start=10, end=21),
        placed=True,
    )
    value = CheckedValue(
        position_id=PositionId("1"),
        clause_id=clause_id,
        evidence=evidence,
        raw_value="30 days",
        number=Decimal(30),
        range_high=Decimal(60),
        unit_as_written="days",
        start_point_as_written="the invoice date",
        answer=Answer.CONDITIONAL_YES,
        condition=Span(start=22, end=40),
        vague=False,
        amount=Decimal("1500.00"),
        total=Decimal(5000),
        reasons=(ReasonCode.RANGE, ReasonCode.CONDITIONAL_YES),
        unlimited=False,
    )
    return ExtractionOutcome(
        values=(value,),
        failed_positions=(PositionId("2"),),
        dropped_ids=3,
        governing_laws=(
            GoverningLaw(
                clause_id=ClauseId("c2"),
                place="England and Wales",
                evidence=evidence,
            ),
        ),
        unconfirmed_law_clauses=(ClauseId("c5"),),
    )


def test_output_round_trips_through_the_store() -> None:
    outcome = _outcome()
    assert decode(encode(outcome), ExtractionOutcome, part="extract") == outcome
