"""Mapping a span through the segment map (S8-M3-T1)."""

from clause_tracer.core import Segment, SegmentKind, Span, original_to_sent_span

# The original text is "Acme pays"; the sent text is "⟦Company 1⟧ pays".
SEGMENTS = (
    Segment(
        kind=SegmentKind.ENTITY,
        sent=Span(start=0, end=11),
        original=Span(start=0, end=4),
        entity_id="e1",
    ),
    Segment(
        kind=SegmentKind.COPY,
        sent=Span(start=11, end=16),
        original=Span(start=4, end=9),
        entity_id=None,
    ),
)


def test_a_span_inside_a_copy_segment_maps_linearly() -> None:
    assert original_to_sent_span(SEGMENTS, Span(start=5, end=7)) == Span(start=12, end=14)


def test_a_span_that_touches_an_entity_widens_to_it() -> None:
    assert original_to_sent_span(SEGMENTS, Span(start=2, end=6)) == Span(start=0, end=13)


def test_a_span_in_no_segment_gives_none() -> None:
    assert original_to_sent_span(SEGMENTS, Span(start=20, end=22)) is None
