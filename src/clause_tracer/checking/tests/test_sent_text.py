"""The text sent to the AI and its map back to the placeholder text (S8-M3-T1)."""

from hypothesis import assume, given
from hypothesis import strategies as st

from clause_tracer.checking.sent_text import (
    DELETE_REASONS,
    HIDDEN_MARKER,
    MARKER_REASONS,
    SentText,
    build_sent_text,
    map_sent_span,
    sent_span_of,
)
from clause_tracer.core import (
    PLACEHOLDER_CLOSE,
    PLACEHOLDER_OPEN,
    HiddenReason,
    HiddenText,
    PlaceholderText,
    Segment,
    SegmentKind,
    Span,
)


def placeholder_of(text: str) -> PlaceholderText:
    """A placeholder text with no entity: one copy segment over the whole text."""

    return PlaceholderText(
        text=text,
        entities=(),
        segments=(
            Segment(
                kind=SegmentKind.COPY,
                sent=Span(start=0, end=len(text)),
                original=Span(start=0, end=len(text)),
                entity_id=None,
            ),
        ),
    )


def hidden(span: Span | None, reason: HiddenReason) -> HiddenText:
    """One hidden finding with no page boxes."""

    return HiddenText(span=span, reason=reason, boxes=())


def test_no_findings_leaves_the_text_unchanged() -> None:
    text = "Pay in 30 days."
    sent = build_sent_text(placeholder_of(text), (), ())
    assert sent.text == text
    assert sent.to_placeholder == tuple(range(len(text)))
    assert sent.to_placeholder_end == tuple(range(1, len(text) + 1))


def test_tiny_font_span_becomes_the_marker() -> None:
    sent = build_sent_text(
        placeholder_of("keep hidden keep"),
        (hidden(Span(start=5, end=11), HiddenReason.TINY_FONT),),
        (),
    )
    assert sent.text == f"keep {HIDDEN_MARKER} keep"


def test_a_marker_character_maps_to_the_start_of_the_replaced_span() -> None:
    sent = build_sent_text(
        placeholder_of("keep hidden keep"),
        (hidden(Span(start=5, end=11), HiddenReason.TINY_FONT),),
        (),
    )
    marker = Span(start=5, end=5 + len(HIDDEN_MARKER))
    for index in range(marker.start, marker.end):
        assert sent.to_placeholder[index] == 5
        assert sent.to_placeholder_end[index] == 11


def test_low_contrast_is_sent_as_is() -> None:
    sent = build_sent_text(
        placeholder_of("faint words"),
        (hidden(Span(start=0, end=5), HiddenReason.LOW_CONTRAST),),
        (),
    )
    assert sent.text == "faint words"


def test_invisible_text_is_sent_as_is() -> None:
    sent = build_sent_text(
        placeholder_of("invisible words"),
        (hidden(Span(start=0, end=9), HiddenReason.INVISIBLE_TEXT),),
        (),
    )
    assert sent.text == "invisible words"


def test_zero_width_and_bidi_and_tag_characters_are_deleted() -> None:
    text = "a\u200bb\u202ec\U000e0041d"
    sent = build_sent_text(
        placeholder_of(text),
        (
            hidden(Span(start=1, end=2), HiddenReason.ZERO_WIDTH),
            hidden(Span(start=3, end=4), HiddenReason.BIDI_CONTROL),
            hidden(Span(start=5, end=6), HiddenReason.TAG_CHARACTER),
        ),
        (),
    )
    assert sent.text == "abcd"
    assert sent.to_placeholder == (0, 2, 4, 6)


def test_a_hidden_finding_with_no_span_changes_nothing() -> None:
    sent = build_sent_text(
        placeholder_of("abc"),
        (hidden(None, HiddenReason.HIDDEN_LAYER),),
        (),
    )
    assert sent.text == "abc"
    assert sent.to_placeholder == (0, 1, 2)


def test_overlapping_spans_merge_into_one_marker() -> None:
    sent = build_sent_text(
        placeholder_of("0123456789"),
        (
            hidden(Span(start=2, end=5), HiddenReason.TINY_FONT),
            hidden(Span(start=4, end=7), HiddenReason.OFF_PAGE),
        ),
        (),
    )
    assert sent.text == f"01{HIDDEN_MARKER}789"
    assert sent.text.count(HIDDEN_MARKER) == 1
    marker = Span(start=2, end=2 + len(HIDDEN_MARKER))
    for index in range(marker.start, marker.end):
        assert sent.to_placeholder[index] == 2
        assert sent.to_placeholder_end[index] == 7


def test_furniture_is_left_out() -> None:
    sent = build_sent_text(
        placeholder_of("head body foot"),
        (),
        (Span(start=0, end=4), Span(start=10, end=14)),
    )
    assert sent.text == " body "
    assert sent.to_placeholder == (4, 5, 6, 7, 8, 9)


@given(st.data())
def test_map_sent_span_round_trip(data: st.DataObject) -> None:
    text = data.draw(st.text())
    assume(len(text) >= 2)
    first = data.draw(st.integers(min_value=0, max_value=len(text) - 1))
    last = data.draw(st.integers(min_value=first + 1, max_value=len(text)))
    sent = build_sent_text(
        placeholder_of(text),
        (hidden(Span(start=first, end=last), HiddenReason.TINY_FONT),),
        (),
    )
    right_start = first + len(HIDDEN_MARKER)
    if first > 0:
        start = data.draw(st.integers(min_value=0, max_value=first - 1))
        end = data.draw(st.integers(min_value=start + 1, max_value=first))
    elif last < len(text):
        start = data.draw(st.integers(min_value=right_start, max_value=len(sent.text) - 1))
        end = data.draw(st.integers(min_value=start + 1, max_value=len(sent.text)))
    else:
        assume(False)
        return
    span = Span(start=start, end=end)
    mapped = map_sent_span(sent, span)
    assert sent.text[span.start : span.end] == text[mapped.start : mapped.end]


def test_every_marker_reason_is_listed_in_hidden_reason() -> None:
    sent_as_is = {
        HiddenReason.LOW_CONTRAST,
        HiddenReason.INVISIBLE_TEXT,
        HiddenReason.HIDDEN_LAYER,
        HiddenReason.WORD_PART_NEVER_SHOWN,
    }
    listed = set(MARKER_REASONS) | set(DELETE_REASONS) | sent_as_is
    assert listed == set(HiddenReason)


def test_sent_span_of_inverts_map_sent_span() -> None:
    sent = build_sent_text(
        placeholder_of("keep hidden keep"),
        (hidden(Span(start=5, end=11), HiddenReason.TINY_FONT),),
        (),
    )
    for span in (Span(start=0, end=5), Span(start=11, end=16)):
        found = sent_span_of(sent, span)
        assert found is not None
        assert map_sent_span(sent, found) == span


def test_sent_span_of_a_removed_span_is_none() -> None:
    sent = build_sent_text(
        placeholder_of("abc"),
        (hidden(Span(start=1, end=2), HiddenReason.ZERO_WIDTH),),
        (),
    )
    assert sent_span_of(sent, Span(start=1, end=2)) is None


def test_the_marker_holds_no_placeholder_marks() -> None:
    assert PLACEHOLDER_OPEN not in HIDDEN_MARKER
    assert PLACEHOLDER_CLOSE not in HIDDEN_MARKER


def test_map_sent_span_refuses_an_empty_span() -> None:
    sent = build_sent_text(placeholder_of("abc"), (), ())
    try:
        map_sent_span(sent, Span(start=1, end=1))
    except ValueError:
        pass
    else:
        raise AssertionError("an empty span must raise ValueError")


def test_map_sent_span_refuses_a_span_outside_the_text() -> None:
    sent = build_sent_text(placeholder_of("abc"), (), ())
    try:
        map_sent_span(sent, Span(start=0, end=4))
    except ValueError:
        pass
    else:
        raise AssertionError("a span outside the text must raise ValueError")


def test_the_shape_holds_its_fields() -> None:
    sent = build_sent_text(placeholder_of("ab"), (), ())
    assert isinstance(sent, SentText)
    assert sent.text == "ab"


OVERLAP_TEXT = "aaaa HIDDEN bbbb"
HIDDEN_SPAN = Span(start=5, end=11)


def test_a_delete_inside_a_marker_is_absorbed() -> None:
    sent = build_sent_text(
        placeholder_of(OVERLAP_TEXT),
        (
            hidden(HIDDEN_SPAN, HiddenReason.TINY_FONT),
            hidden(Span(start=6, end=7), HiddenReason.ZERO_WIDTH),
        ),
        (),
    )
    assert sent.text == f"aaaa {HIDDEN_MARKER} bbbb"


def test_a_delete_next_to_a_marker_is_removed() -> None:
    sent = build_sent_text(
        placeholder_of(OVERLAP_TEXT),
        (
            hidden(HIDDEN_SPAN, HiddenReason.TINY_FONT),
            hidden(Span(start=4, end=5), HiddenReason.ZERO_WIDTH),
        ),
        (),
    )
    assert sent.text == f"aaaa{HIDDEN_MARKER} bbbb"


def test_furniture_inside_a_marker_splits_it_in_two() -> None:
    sent = build_sent_text(
        placeholder_of(OVERLAP_TEXT),
        (hidden(HIDDEN_SPAN, HiddenReason.TINY_FONT),),
        (Span(start=7, end=9),),
    )
    assert sent.text == f"aaaa {HIDDEN_MARKER}{HIDDEN_MARKER} bbbb"
    marker_characters = range(5, 5 + 2 * len(HIDDEN_MARKER))
    for index in marker_characters:
        assert sent.to_placeholder[index] == 5
        assert sent.to_placeholder_end[index] == 11


def test_touching_marker_spans_stay_two_markers() -> None:
    sent = build_sent_text(
        placeholder_of(OVERLAP_TEXT),
        (
            hidden(Span(start=5, end=8), HiddenReason.TINY_FONT),
            hidden(Span(start=8, end=11), HiddenReason.COMMENT),
        ),
        (),
    )
    assert sent.text == f"aaaa {HIDDEN_MARKER}{HIDDEN_MARKER} bbbb"


def test_furniture_over_a_delete_removes_both() -> None:
    sent = build_sent_text(
        placeholder_of(OVERLAP_TEXT),
        (hidden(Span(start=5, end=11), HiddenReason.ZERO_WIDTH),),
        (Span(start=7, end=9),),
    )
    assert sent.text == "aaaa  bbbb"


def test_a_marker_over_the_whole_text_is_one_marker() -> None:
    sent = build_sent_text(
        placeholder_of(OVERLAP_TEXT),
        (hidden(Span(start=0, end=16), HiddenReason.OFF_PAGE),),
        (),
    )
    assert sent.text == HIDDEN_MARKER
