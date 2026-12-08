"""Map a span of one text through a segment map (S8-M3-T1).

The segments of a PlaceholderText tile the contract text and the
placeholder text. This module holds the forward map, from the contract
text to the sent text; privacy holds the reverse map of a sent span back
to the contract (B1: each module keeps its own direction).

Input:   segments that tile both texts, and a span of the original text.
Output:  the matching span of the sent text, or None when no segment
         covers the span.
Raises:  nothing.
Effects: none (T1).
"""

from collections.abc import Sequence

from clause_tracer.core.enums import SegmentKind
from clause_tracer.core.placeholders import Segment
from clause_tracer.core.wording import Span


def original_to_sent_span(segments: Sequence[Segment], span: Span) -> Span | None:
    """Map one span of the original text to the sent text.

    An ENTITY or ESCAPE segment that the span touches widens the span to
    the whole segment; a COPY segment maps linearly. An empty span has no
    counterpart and gives None.
    """

    if span.start >= span.end:
        return None
    overlapping = [
        segment
        for segment in segments
        if segment.original.start < span.end and span.start < segment.original.end
    ]
    if not overlapping:
        return None
    first = overlapping[0]
    last = overlapping[-1]
    return Span(start=_map_start(first, span.start), end=_map_end(last, span.end))


def _map_start(segment: Segment, index: int) -> int:
    """The sent index of the first character, widened over a non-copy segment."""

    if segment.kind is SegmentKind.COPY:
        inside = max(index, segment.original.start) - segment.original.start
        return segment.sent.start + inside
    return segment.sent.start


def _map_end(segment: Segment, index: int) -> int:
    """The sent index after the last character, widened over a non-copy segment."""

    if segment.kind is SegmentKind.COPY:
        inside = min(index, segment.original.end) - segment.original.start
        return segment.sent.start + inside
    return segment.sent.end
