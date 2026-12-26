"""The engine events (S6-M4-T9, N16).

Every event carries the review id, so a caller can tell two reviews apart
in one stream. The command line prints them to standard error, one JSON
object per line (system design 6.1).
"""

import dataclasses
import json
from collections.abc import Callable, Mapping
from decimal import Decimal
from types import MappingProxyType
from typing import TextIO

from clause_tracer.core import ReviewId


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class StepStarted:
    review_id: ReviewId
    step: str
    index: int
    total: int


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class CallFinished:
    review_id: ReviewId
    step: str
    attempt: int
    cost_usd: Decimal | None
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class StepFinished:
    review_id: ReviewId
    step: str
    index: int
    total: int
    from_store: bool


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class ReviewReady:
    review_id: ReviewId


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class ReviewInterrupted:
    review_id: ReviewId
    code: str
    step: str | None
    index: int | None
    known_usd: Decimal | None
    unpriced_calls: int | None


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class ReviewFailed:
    review_id: ReviewId
    code: str
    step: str | None
    index: int | None
    known_usd: Decimal | None
    unpriced_calls: int | None


Event = StepStarted | CallFinished | StepFinished | ReviewReady | ReviewInterrupted | ReviewFailed
EventSink = Callable[[Event], None]

# The fields that hold money. The log keeps them; standard error does not (S12D-M2-T4).
MONEY_FIELDS: frozenset[str] = frozenset({"cost_usd", "known_usd", "unpriced_calls"})

EVENT_NAMES: Mapping[type, str] = MappingProxyType(
    {
        StepStarted: "step_started",
        CallFinished: "call_finished",
        StepFinished: "step_finished",
        ReviewReady: "review_ready",
        ReviewInterrupted: "review_interrupted",
        ReviewFailed: "review_failed",
    }
)


def event_json(event: Event, *, money: bool = True) -> str:
    """One event as one line of sorted JSON; a Decimal keeps its exact text.

    With `money=False` the money fields are left out.
    """

    data: dict[str, object] = {"event": EVENT_NAMES[type(event)]}
    for field in dataclasses.fields(event):
        if not money and field.name in MONEY_FIELDS:
            continue
        value = getattr(event, field.name)
        data[field.name] = str(value) if isinstance(value, Decimal) else value
    return json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def stream_sink(stream: TextIO) -> EventSink:
    """A sink that writes each event to one stream, with no money, and flushes it."""

    def sink(event: Event) -> None:
        stream.write(event_json(event, money=False) + "\n")
        stream.flush()

    return sink
