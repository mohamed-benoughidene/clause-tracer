"""The rules for a review that is Done (S12A-M4-T1, Spec 4.4 and 6.3).

A position is checked when its check holds a decision. A review is Done
when every position is checked and the user has ticked the not-covered
parts, when the review has any. Pure rules: no files, clock or store.
"""

from collections.abc import Sequence

from clause_tracer.core.ids import PositionId
from clause_tracer.core.store_records import PositionCheck
from clause_tracer.core.user_state import NotCoveredRead


def checked_count(position_ids: Sequence[PositionId], checks: Sequence[PositionCheck]) -> int:
    """Count the positions that have a decided check.

    Input:   the position ids of the review, and its saved checks.
    Output:  how many ids have a check whose decision is not None. An id
             counts once, and a check for an unknown id does not count.
    Raises:  nothing.
    Effects: none.
    """

    decided = {check.position_id for check in checks if check.decision is not None}
    return len({position_id for position_id in position_ids if position_id in decided})


def is_review_done(
    position_ids: Sequence[PositionId],
    checks: Sequence[PositionCheck],
    not_covered_count: int,
    not_covered_read: NotCoveredRead | None,
) -> bool:
    """Say whether a review is Done.

    Input:   the position ids, the checks, the count of not-covered parts,
             and the saved tick record, or None.
    Output:  True when every position is checked and either there are no
             not-covered parts or the tick is set.
    Raises:  nothing.
    Effects: none.
    """

    every_position_checked = checked_count(position_ids, checks) == len(set(position_ids))
    tick_is_needed = not_covered_count > 0
    tick_is_set = not_covered_read is not None
    return every_position_checked and (not tick_is_needed or tick_is_set)
