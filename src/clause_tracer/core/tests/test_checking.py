"""The Done rules of a review (S12A-M4-T1, Spec 4.4 and 6.3)."""

from datetime import UTC, datetime

from clause_tracer.core import (
    CheckDecision,
    Level,
    NotCoveredRead,
    PositionCheck,
    PositionId,
    ReviewId,
    checked_count,
    is_review_done,
)

CHANGED_AT = datetime(2026, 12, 19, 9, 0, tzinfo=UTC)
IDS = (PositionId("p1"), PositionId("p2"), PositionId("p3"))


def _check(position_id: str, decision: CheckDecision | None) -> PositionCheck:
    return PositionCheck(
        review_id=ReviewId("r1"),
        position_id=PositionId(position_id),
        schema_version=1,
        decision=decision,
        your_label=Level.ACCEPTABLE if decision is CheckDecision.CHANGED else None,
        note=None,
        changed_at=CHANGED_AT,
    )


def _tick() -> NotCoveredRead:
    return NotCoveredRead(
        review_id=ReviewId("r1"),
        schema_version=1,
        count=2,
        changed_at=CHANGED_AT,
    )


def _all_checked() -> tuple[PositionCheck, ...]:
    return tuple(_check(position_id, CheckDecision.LOOKS_RIGHT) for position_id in IDS)


def test_nothing_checked_is_not_done() -> None:
    assert is_review_done(IDS, (), not_covered_count=0, not_covered_read=None) is False


def test_all_checked_with_the_tick_is_done() -> None:
    assert is_review_done(IDS, _all_checked(), not_covered_count=2, not_covered_read=_tick())


def test_all_checked_without_the_tick_is_not_done() -> None:
    assert is_review_done(IDS, _all_checked(), not_covered_count=2, not_covered_read=None) is False


def test_all_checked_and_no_not_covered_parts_needs_no_tick() -> None:
    assert is_review_done(IDS, _all_checked(), not_covered_count=0, not_covered_read=None)


def test_a_position_set_back_to_unchecked_is_not_done() -> None:
    checks = (*_all_checked()[:-1], _check("p3", None))
    assert is_review_done(IDS, checks, not_covered_count=0, not_covered_read=None) is False


def test_a_check_for_an_unknown_position_is_ignored() -> None:
    checks = (*_all_checked(), _check("p9", CheckDecision.LOOKS_RIGHT))
    assert checked_count(IDS, checks) == 3
    assert is_review_done(IDS, checks, not_covered_count=0, not_covered_read=None)


def test_a_position_listed_twice_counts_once() -> None:
    ids = (PositionId("p1"), PositionId("p1"))
    assert checked_count(ids, [_check("p1", CheckDecision.CHANGED)]) == 1


def test_checked_count_counts_each_decision() -> None:
    checks = [
        _check("p1", CheckDecision.LOOKS_RIGHT),
        _check("p2", CheckDecision.ASK_ABOUT_IT),
        _check("p3", CheckDecision.CHANGED),
        _check("p4", CheckDecision.DOES_NOT_MATTER),
    ]
    ids = (PositionId("p1"), PositionId("p2"), PositionId("p3"), PositionId("p4"))
    assert checked_count(ids, checks) == 4


def test_empty_review_with_no_not_covered_parts_is_done() -> None:
    assert is_review_done((), (), not_covered_count=0, not_covered_read=None)
