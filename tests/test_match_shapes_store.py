"""The match shapes round-trip through the store's codec (S8-M4-T3).

This is an integration test: it joins `core` shapes with `adapters`.
It lives in the top-level `tests/` folder because pipeline modules never
import adapters.
"""

from clause_tracer.adapters.storage.codec import decode, encode
from clause_tracer.core import (
    CallFailed,
    ClauseId,
    MatchFound,
    MatchOutcome,
    MatchUnconfirmed,
    NothingFound,
    PositionId,
    PositionMatch,
)


def _outcome_with_each_result() -> MatchOutcome:
    first = PositionId("p1")
    second = PositionId("p2")
    third = PositionId("p3")
    fourth = PositionId("p4")
    return MatchOutcome(
        matches=(
            PositionMatch(
                position_id=first,
                result=MatchFound(
                    position_id=first,
                    clause_ids=(ClauseId("c1"), ClauseId("c2")),
                ),
            ),
            PositionMatch(
                position_id=second,
                result=MatchUnconfirmed(
                    position_id=second,
                    clauses_to_read=(ClauseId("c3"),),
                ),
            ),
            PositionMatch(
                position_id=third,
                result=NothingFound(
                    position_id=third,
                    searches=("position_pass", "clause_pass"),
                ),
            ),
            PositionMatch(
                position_id=fourth,
                result=CallFailed(code="model_timeout"),
            ),
        ),
        governing_law=(ClauseId("c4"),),
        dropped_ids=2,
    )


def test_shapes_round_trip_through_the_store() -> None:
    outcome = _outcome_with_each_result()
    assert decode(encode(outcome), MatchOutcome, part="match") == outcome
