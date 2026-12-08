"""The text sent to the AI, with a map back to the placeholder text (S8-M3-T1).

Hidden text that can carry an instruction is replaced by one fixed
marker, invisible characters are deleted, and page furniture is left
out. Every character of the sent text maps to the span of the
placeholder text that it stands for, so a quote can be mapped back
exactly. The second stage of the map, placeholder text to the contract
text, is the segment map of privacy.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from clause_tracer.core import (
    HiddenReason,
    HiddenText,
    PlaceholderText,
    Span,
    original_to_sent_span,
)

HIDDEN_MARKER: Final[str] = "[hidden text removed]"
MARKER_REASONS: Final[frozenset[HiddenReason]] = frozenset(
    {
        HiddenReason.TINY_FONT,
        HiddenReason.OFF_PAGE,
        HiddenReason.WORD_HIDDEN_RUN,
        HiddenReason.COMMENT,
    }
)
DELETE_REASONS: Final[frozenset[HiddenReason]] = frozenset(
    {
        HiddenReason.ZERO_WIDTH,
        HiddenReason.BIDI_CONTROL,
        HiddenReason.TAG_CHARACTER,
    }
)

# What happens to one character of the placeholder text. A higher value wins
# when spans overlap: furniture is never sent, a marker keeps the position of
# hidden words, and an invisible character outside a marker is dropped.
_KEEP: Final[int] = 0
_DELETE: Final[int] = 1
_MARKER: Final[int] = 2
_FURNITURE: Final[int] = 3


@dataclass(frozen=True, slots=True, kw_only=True)
class SentText:
    """The text that leaves the computer, with its index map.

    to_placeholder and to_placeholder_end hold one entry for each code
    point of text: the first index, and the index after the last
    character, of the placeholder text that the code point stands for.
    A copied character i has i and i + 1; a marker character has the
    first index and the end of the whole replaced span.
    """

    text: str
    to_placeholder: tuple[int, ...]
    to_placeholder_end: tuple[int, ...]


def _merge(spans: Sequence[Span]) -> tuple[Span, ...]:
    """The union of the spans, sorted, with overlapping spans merged."""

    merged: list[Span] = []
    for span in sorted(spans, key=lambda item: (item.start, item.end)):
        if merged and span.start < merged[-1].end:
            last = merged[-1]
            merged[-1] = Span(start=last.start, end=max(last.end, span.end))
        else:
            merged.append(span)
    return tuple(merged)


def _continues_marker(
    action: Sequence[int], marker_at: Sequence[Span | None], index: int, owner: Span
) -> bool:
    """True when the character at index is a marker character of the same owner span."""

    is_marker = action[index] == _MARKER
    has_same_owner = marker_at[index] == owner
    return is_marker and has_same_owner


def _mapped(placeholder: PlaceholderText, span: Span) -> Span | None:
    """The span in the placeholder text, or None when it has no counterpart."""

    return original_to_sent_span(placeholder.segments, span)


def build_sent_text(
    placeholder: PlaceholderText,
    hidden: Sequence[HiddenText],
    furniture: Sequence[Span],
) -> SentText:
    """Build the text that is sent, with the map back to the placeholder text.

    Input:   the placeholder text; the document's hidden findings; the
             spans of the page furniture.
    Output:  the sent text and its index map.
    Raises:  nothing.
    Effects: none (T1).

    A hidden finding with a span is mapped through the segments: an
    entity or escape segment that it touches widens it to the whole
    segment. Overlapping marker spans become one marker. Findings of a
    reason that is sent as they are (low contrast, invisible text, hidden
    layer, a word part never shown) change nothing; a finding with no
    span is not in the text and changes nothing.
    """

    length = len(placeholder.text)
    action = [_KEEP] * length
    marker_at: list[Span | None] = [None] * length
    marker_spans: list[Span] = []
    delete_spans: list[Span] = []
    furniture_spans: list[Span] = []
    for finding in hidden:
        if finding.span is None:
            continue
        span = _mapped(placeholder, finding.span)
        if span is None:
            continue
        if finding.reason in MARKER_REASONS:
            marker_spans.append(span)
        elif finding.reason in DELETE_REASONS:
            delete_spans.append(span)
    for furniture_span in furniture:
        span = _mapped(placeholder, furniture_span)
        if span is not None:
            furniture_spans.append(span)

    for span in _merge(delete_spans):
        for index in range(span.start, span.end):
            action[index] = max(action[index], _DELETE)
    for span in _merge(marker_spans):
        for index in range(span.start, span.end):
            if action[index] < _MARKER:
                action[index] = _MARKER
                marker_at[index] = span
    for span in _merge(furniture_spans):
        for index in range(span.start, span.end):
            action[index] = _FURNITURE

    pieces: list[str] = []
    to_placeholder: list[int] = []
    to_placeholder_end: list[int] = []
    index = 0
    while index < length:
        current = action[index]
        if current == _KEEP:
            pieces.append(placeholder.text[index])
            to_placeholder.append(index)
            to_placeholder_end.append(index + 1)
            index += 1
        elif current in (_DELETE, _FURNITURE):
            index += 1
        else:
            owner = marker_at[index]
            if owner is None:
                raise ValueError("a marker character has no span")
            run_end = index
            while run_end < length and _continues_marker(action, marker_at, run_end, owner):
                run_end += 1
            pieces.append(HIDDEN_MARKER)
            for _ in HIDDEN_MARKER:
                to_placeholder.append(owner.start)
                to_placeholder_end.append(owner.end)
            index = run_end

    return SentText(
        text="".join(pieces),
        to_placeholder=tuple(to_placeholder),
        to_placeholder_end=tuple(to_placeholder_end),
    )


def map_sent_span(sent: SentText, span: Span) -> Span:
    """Map one span of the sent text back to the placeholder text.

    Input:   the sent text and a non-empty span of it.
    Output:  the covering span of the placeholder text. A span inside a
             marker maps to the whole replaced span.
    Raises:  ValueError for an empty span or a span outside the text.
    Effects: none (T1).
    """

    span_is_empty_or_outside_text = (
        span.start < 0 or span.end > len(sent.text) or span.start >= span.end
    )
    if span_is_empty_or_outside_text:
        raise ValueError("sent text: span is outside the text")
    return Span(
        start=sent.to_placeholder[span.start],
        end=sent.to_placeholder_end[span.end - 1],
    )


def sent_span_of(sent: SentText, span: Span) -> Span | None:
    """Map one span of the placeholder text forward to the sent text.

    Input:   the sent text and a span of the placeholder text.
    Output:  the smallest span of sent.text whose characters all map into
             the span, or None when no character maps into it (the whole
             span was removed).
    Raises:  nothing.
    Effects: none (T1).
    """

    indexes = [
        index
        for index in range(len(sent.text))
        if span.start <= sent.to_placeholder[index] and sent.to_placeholder_end[index] <= span.end
    ]
    if not indexes:
        return None
    return Span(start=indexes[0], end=indexes[-1] + 1)
