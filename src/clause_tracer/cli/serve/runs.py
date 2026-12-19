"""The run thread's constants and helpers (S12A-M3-T5).

Input:   a review id and the error that ended a run.
Output:  the wait of a join, and the failed event.
Effects: none.
"""

from clause_tracer.cli.events import ReviewFailed
from clause_tracer.cli.serve.errors import error_body
from clause_tracer.core import ReviewId

RUN_JOIN_SECONDS = 10


def failed_event(review_id: ReviewId, error: BaseException) -> ReviewFailed:
    """One failed event, with the code of the error and no step or money."""

    code = error_body(error)["code"]
    return ReviewFailed(
        review_id=review_id,
        code=str(code),
        step=None,
        index=None,
        known_usd=None,
        unpriced_calls=None,
    )
