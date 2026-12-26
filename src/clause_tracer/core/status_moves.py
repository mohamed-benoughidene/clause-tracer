"""The Spec 6.3 transition table, one pure table (S6-M1-T3, Q-B2).

`None` stands for "(new)", so a review is made as a Draft and nothing else.
Deleting is not a status and is not in the table.
"""

from clause_tracer.core.enums import ReviewStatus

# The statuses in which a review's private mode may change (Spec 8.2, stage 12d).
PRIVATE_MODE_STATUSES: frozenset[ReviewStatus] = frozenset(
    {ReviewStatus.DRAFT, ReviewStatus.INTERRUPTED}
)

ALLOWED_MOVES: frozenset[tuple[ReviewStatus | None, ReviewStatus]] = frozenset(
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


def can_move(current: ReviewStatus | None, new: ReviewStatus) -> bool:
    """True when Spec 6.3 allows a review to move from `current` to `new`."""

    return (current, new) in ALLOWED_MOVES
