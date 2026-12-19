"""The engine events (S6-M4-T9, N16)."""

import dataclasses
import io
from decimal import Decimal

from clause_tracer.cli.events import (
    CallFinished,
    ReviewFailed,
    ReviewInterrupted,
    ReviewReady,
    StepFinished,
    StepStarted,
    event_json,
    stream_sink,
)
from clause_tracer.core import ReviewId


def test_every_event_starts_with_review_id() -> None:
    for shape in (StepStarted, CallFinished, StepFinished, ReviewInterrupted, ReviewFailed):
        assert dataclasses.fields(shape)[0].name == "review_id"


def test_event_json_is_one_sorted_line() -> None:
    event = StepStarted(review_id=ReviewId("review-1"), step="count", index=1, total=2)
    assert event_json(event) == (
        '{"event":"step_started","index":1,"review_id":"review-1","step":"count","total":2}'
    )


def test_cost_is_written_as_text() -> None:
    priced = CallFinished(
        review_id=ReviewId("review-1"),
        step="echo",
        attempt=1,
        cost_usd=Decimal("0.0010"),
        input_tokens=10,
        cached_input_tokens=0,
        output_tokens=5,
    )
    assert '"cost_usd":"0.0010"' in event_json(priced)
    unpriced = dataclasses.replace(priced, cost_usd=None)
    assert '"cost_usd":null' in event_json(unpriced)


def test_review_ready_line() -> None:
    event = ReviewReady(review_id=ReviewId("r"))
    assert event_json(event) == '{"event":"review_ready","review_id":"r"}'


def test_stream_sink_writes_lines() -> None:
    stream = io.StringIO()
    sink = stream_sink(stream)
    sink(StepStarted(review_id=ReviewId("review-1"), step="count", index=1, total=1))
    sink(
        StepFinished(
            review_id=ReviewId("review-1"), step="count", index=1, total=1, from_store=True
        )
    )
    assert stream.getvalue().splitlines() == [
        '{"event":"step_started","index":1,"review_id":"review-1","step":"count","total":1}',
        (
            '{"event":"step_finished","from_store":true,"index":1,"review_id":"review-1",'
            '"step":"count","total":1}'
        ),
    ]
