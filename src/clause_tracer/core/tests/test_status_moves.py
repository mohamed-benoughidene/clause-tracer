"""The Spec 6.3 transition table (S6-M1-T3, Q-B2)."""

from clause_tracer.core import ALLOWED_MOVES, ReviewStatus, can_move


def test_allowed_moves_match_spec_6_3() -> None:
    expected = frozenset(
        {
            (None, ReviewStatus.DRAFT),
            (ReviewStatus.DRAFT, ReviewStatus.RUNNING),
            (ReviewStatus.RUNNING, ReviewStatus.READY_TO_CHECK),
            (ReviewStatus.RUNNING, ReviewStatus.INTERRUPTED),
            (ReviewStatus.RUNNING, ReviewStatus.FAILED),
            (ReviewStatus.INTERRUPTED, ReviewStatus.RUNNING),
            (ReviewStatus.FAILED, ReviewStatus.RUNNING),
            (ReviewStatus.READY_TO_CHECK, ReviewStatus.DONE),
            (ReviewStatus.DONE, ReviewStatus.READY_TO_CHECK),
            (ReviewStatus.READY_TO_CHECK, ReviewStatus.RUNNING),
            (ReviewStatus.DONE, ReviewStatus.RUNNING),
        }
    )
    assert expected == ALLOWED_MOVES


def test_every_other_move_is_refused() -> None:
    allowed = 0
    refused = 0
    for current in (None, *ReviewStatus):
        for new in ReviewStatus:
            if can_move(current, new):
                allowed += 1
            else:
                refused += 1
    assert allowed == 11
    assert refused == 31


def test_same_status_is_not_a_move() -> None:
    for status in ReviewStatus:
        assert can_move(status, status) is False


def test_only_a_new_review_becomes_a_draft() -> None:
    for current in (None, *ReviewStatus):
        assert can_move(current, ReviewStatus.DRAFT) is (current is None)
