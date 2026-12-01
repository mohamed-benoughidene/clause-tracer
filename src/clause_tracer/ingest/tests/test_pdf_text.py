"""The canonical text of a page, built from records (S5-M4-T4)."""

import math
from collections.abc import Sequence

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clause_tracer.core import Glyph, PageBox, Span
from clause_tracer.ingest._pdf_model import CharRecord
from clause_tracer.ingest._pdf_text import (
    PageText,
    _is_noncharacter,
    build_page_text,
    join_pages,
)
from clause_tracer.ingest._thresholds import LINE_BREAK_RATIO


def rec(
    index: int,
    char: str | int,
    x: float,
    baseline: float,
    size: float = 10.0,
    **flags: object,
) -> CharRecord:
    """One made-up record: a box of width 5 and height `size` at `x`."""
    code = ord(char) if isinstance(char, str) else char
    box = PageBox(page=1, x0=x, top=baseline - size, x1=x + 5.0, bottom=baseline)
    fields: dict[str, object] = {
        "page": 1,
        "index": index,
        "code": code,
        "box": box,
        "origin_y": baseline,
        "size": size,
        "fill": (0, 0, 0, 255),
        "render_mode": 0,
        "generated": False,
        "hyphen": False,
        "unicode_error": False,
        "obj": index + 1,
    }
    fields.update(flags)
    return CharRecord(**fields)  # type: ignore[arg-type]


def page_text(records: Sequence[CharRecord]) -> PageText:
    return build_page_text(1, records)


def test_one_line() -> None:
    page = page_text([rec(0, "H", 72.0, 100.0), rec(1, "i", 78.0, 100.0)])

    assert page.text == "Hi"
    assert page.char_map == (0, 1)
    assert page.record_of_char == (0, 1)
    assert len(page.glyphs) == 2
    assert page.undecodable == ()


def test_new_baseline_makes_a_line_break() -> None:
    page = page_text([rec(0, "A", 72.0, 100.0), rec(1, "B", 72.0, 114.0)])

    assert page.text == "A\nB"
    assert page.char_map == (0, None, 1)


def test_small_shift_is_a_superscript() -> None:
    small = page_text([rec(0, "A", 72.0, 100.0), rec(1, "B", 78.0, 96.0)])
    large = page_text([rec(0, "A", 72.0, 100.0), rec(1, "B", 78.0, 100.0 + 7.1)])

    assert small.text == "AB"
    assert large.text == "A\nB"
    assert LINE_BREAK_RATIO == 0.7


def test_generated_space_has_no_glyph() -> None:
    page = page_text(
        [
            rec(0, "A", 72.0, 100.0),
            rec(1, 0x20, 77.0, 100.0, generated=True),
            rec(2, "B", 82.0, 100.0),
        ]
    )

    assert page.text == "A B"
    assert page.char_map == (0, None, 1)
    assert page.record_of_char == (0, None, 2)


def test_generated_crlf_is_dropped_and_replaced() -> None:
    page = page_text(
        [
            rec(0, "A", 72.0, 100.0),
            rec(1, 0x0D, 77.0, 100.0, generated=True),
            rec(2, 0x0A, 77.0, 100.0, generated=True),
            rec(3, "B", 72.0, 114.0),
        ]
    )

    assert page.text == "A\nB"
    assert page.char_map == (0, None, 1)


def test_generated_crlf_on_the_same_baseline_is_dropped() -> None:
    page = page_text(
        [
            rec(0, "A", 72.0, 100.0),
            rec(1, 0x0D, 77.0, 100.0, generated=True),
            rec(2, 0x0A, 77.0, 100.0, generated=True),
            rec(3, "B", 82.0, 100.0),
        ]
    )

    assert page.text == "AB"


def test_short_object_on_a_new_baseline_does_not_glue() -> None:
    page = page_text([rec(0, "1", 72.0, 100.0), rec(1, "0", 72.0, 16.0), rec(2, "3", 78.0, 16.0)])

    assert page.text == "1\n03"


def test_ligature_is_one_glyph() -> None:
    page = page_text(
        [
            rec(0, "f", 72.0, 100.0, obj=7),
            rec(1, "i", 72.0, 100.0, obj=7),
        ]
    )

    assert page.text == "fi"
    assert page.char_map == (0, 0)
    assert len(page.glyphs) == 1


def test_equal_boxes_of_two_objects_are_not_merged() -> None:
    page = page_text(
        [
            rec(0, "f", 72.0, 100.0, obj=7),
            rec(1, "i", 72.0, 100.0, obj=8),
        ]
    )

    assert page.char_map == (0, 1)
    assert len(page.glyphs) == 2


def test_hyphen_is_written() -> None:
    page = page_text([rec(0, 2, 72.0, 100.0, hyphen=True)])

    assert page.text == "-"
    assert page.char_map == (0,)
    assert len(page.glyphs) == 1


def test_undecodable_codes() -> None:
    codes = [0, 0xFFFE, 0xFFFD, 0x01]

    page = page_text(
        [rec(index, code, 72.0 + 6 * index, 100.0) for index, code in enumerate(codes)]
    )

    assert page.text == "\ufffd\ufffd\ufffd\ufffd"
    assert page.undecodable == (Span(start=0, end=4),)
    assert page.char_map == (0, 1, 2, 3)


def test_noncharacters_are_undecodable() -> None:
    codes = [0xFDD0, 0xFDEF, 0xFFFF, 0x1FFFE, 0x10FFFF]

    page = page_text(
        [rec(index, code, 72.0 + 6 * index, 100.0) for index, code in enumerate(codes)]
    )

    assert page.text == "\ufffd" * 5
    assert page.undecodable == (Span(start=0, end=5),)
    assert page.char_map == (0, 1, 2, 3, 4)


def test_neighbours_of_noncharacters_are_read() -> None:
    codes = [0xFDCF, 0xFDF0, 0xFFFC, 0x1FFFD]

    page = page_text(
        [rec(index, code, 72.0 + 6 * index, 100.0) for index, code in enumerate(codes)]
    )

    assert page.text == "".join(chr(code) for code in codes)
    assert page.undecodable == ()


def test_noncharacter_pair_is_undecodable() -> None:
    page = page_text(
        [
            rec(0, 0xD83F, 72.0, 100.0, obj=9),
            rec(1, 0xDFFF, 72.0, 100.0, obj=9),
        ]
    )

    assert page.text == "\ufffd"
    assert page.char_map == (0,)
    assert page.record_of_char == (0,)
    assert page.undecodable == (Span(start=0, end=1),)


def test_there_are_66_noncharacters() -> None:
    assert sum(_is_noncharacter(code) for code in range(0x110000)) == 66


def test_unicode_error_keeps_the_character_and_counts() -> None:
    page = page_text([rec(0, 0x37, 72.0, 100.0, unicode_error=True)])

    assert page.text == "7"
    assert page.undecodable == (Span(start=0, end=1),)


def test_astral_is_one_character() -> None:
    page = page_text(
        [
            rec(0, 0xD83D, 72.0, 100.0, obj=9),
            rec(1, 0xDE00, 72.0, 100.0, obj=9),
        ]
    )

    assert page.text == "\U0001f600"
    assert page.char_map == (0,)
    assert page.record_of_char == (0,)
    assert len(page.glyphs) == 1
    assert page.undecodable == ()


@pytest.mark.parametrize(
    "records",
    [
        [rec(0, 0xD800, 72.0, 100.0)],
        [rec(0, 0xDC00, 72.0, 100.0)],
        [
            rec(0, 0xD800, 72.0, 100.0, obj=1),
            rec(1, 0xDC00, 90.0, 100.0, obj=2),
        ],
    ],
)
def test_lone_surrogate_is_undecodable(records: list[CharRecord]) -> None:
    page = page_text(records)

    assert page.text == "\ufffd" * len(records)
    assert page.char_map == tuple(range(len(records)))
    assert page.undecodable == (Span(start=0, end=len(records)),)


def test_surrogate_pair_with_map_error_counts() -> None:
    page = page_text(
        [
            rec(0, 0xD83D, 72.0, 100.0, obj=9),
            rec(1, 0xDE00, 72.0, 100.0, obj=9, unicode_error=True),
        ]
    )

    assert page.text == "\U0001f600"
    assert page.undecodable == (Span(start=0, end=1),)


def test_empty_records_give_empty_text() -> None:
    page = page_text([])

    assert page == PageText(text="", char_map=(), glyphs=(), undecodable=(), record_of_char=())


def test_no_line_break_at_the_ends() -> None:
    one = page_text([rec(0, "A", 72.0, 100.0)])
    two = page_text([rec(0, "A", 72.0, 100.0), rec(1, "B", 72.0, 114.0)])

    assert one.text == "A"
    assert two.text == "A\nB"
    assert two.text.count("\n") == 1


def _glyph(page: int, top: float) -> Glyph:
    return Glyph(page=page, box=PageBox(page=page, x0=0.0, top=top, x1=5.0, bottom=top + 10.0))


def test_join_pages() -> None:
    first = PageText(
        text="ab",
        char_map=(0, 1),
        glyphs=(_glyph(1, 0.0), _glyph(1, 20.0)),
        undecodable=(Span(start=0, end=1),),
        record_of_char=(0, 1),
    )
    second = PageText(
        text="cd",
        char_map=(0, 1),
        glyphs=(_glyph(2, 0.0), _glyph(2, 20.0)),
        undecodable=(Span(start=1, end=2),),
        record_of_char=(0, 1),
    )

    text, char_map, glyphs, undecodable = join_pages([first, second])

    assert text == "ab\ncd"
    assert char_map == (0, 1, None, 2, 3)
    assert len(glyphs) == 4
    assert glyphs[2].page == 2
    assert undecodable == (Span(start=0, end=1), Span(start=4, end=5))


def test_join_pages_merges_spans_that_touch() -> None:
    page = PageText(
        text="abc",
        char_map=(0, 1, 2),
        glyphs=(_glyph(1, 0.0), _glyph(1, 20.0), _glyph(1, 40.0)),
        undecodable=(Span(start=0, end=1), Span(start=1, end=2)),
        record_of_char=(0, 1, 2),
    )

    _text, _char_map, _glyphs, undecodable = join_pages([page])

    assert undecodable == (Span(start=0, end=2),)


@st.composite
def record_lists(draw: st.DrawFn) -> list[CharRecord]:
    """Records over any code, including a high and a low surrogate in a row."""
    units = draw(st.lists(st.tuples(st.booleans(), st.integers(0, 0x10FFFF)), max_size=8))
    records: list[CharRecord] = []
    for unit, (is_pair, code) in enumerate(units):
        x = 72.0 + 6.0 * unit
        baseline = 100.0 + 20.0 * (unit % 2)
        obj = unit + 1
        if is_pair:
            high = 0xD800 + code % 0x400
            low = 0xDC00 + (code // 0x400) % 0x400
            records.append(rec(len(records), high, x, baseline, obj=obj))
            records.append(rec(len(records), low, x, baseline, obj=obj))
        else:
            records.append(rec(len(records), code, x, baseline, obj=obj))
    return records


@given(records=record_lists())
def test_char_map_length_equals_text_length(records: list[CharRecord]) -> None:
    page = build_page_text(1, records)

    assert len(page.char_map) == len(page.text)
    assert len(page.record_of_char) == len(page.text)
    assert not any(0xD800 <= ord(char) <= 0xDFFF for char in page.text)
    assert all(entry is None or entry < len(page.glyphs) for entry in page.char_map)
    for glyph in page.glyphs:
        assert glyph.page == glyph.box.page


def test_sideways_line_has_no_break() -> None:
    page = page_text(
        [
            rec(0, "A", 300.0, 100.0, origin_x=300.0, direction=(0.0, -1.0)),
            rec(1, "B", 300.0, 90.0, origin_x=300.0, direction=(0.0, -1.0)),
            rec(2, "C", 300.0, 80.0, origin_x=300.0, direction=(0.0, -1.0)),
        ]
    )

    assert page.text == "ABC"


def test_a_turn_starts_a_line() -> None:
    page = page_text(
        [
            rec(0, "A", 72.0, 100.0, origin_x=72.0),
            rec(1, "B", 72.0, 100.0, origin_x=72.0, direction=(0.0, -1.0)),
        ]
    )

    assert page.text == "A\nB"


def test_a_small_turn_stays_on_the_line() -> None:
    small = page_text(
        [
            rec(0, "A", 72.0, 100.0, origin_x=72.0),
            rec(
                1,
                "B",
                78.0,
                100.0,
                origin_x=78.0,
                direction=(math.cos(math.radians(5)), math.sin(math.radians(5))),
            ),
        ]
    )
    large = page_text(
        [
            rec(0, "A", 72.0, 100.0, origin_x=72.0),
            rec(
                1,
                "B",
                78.0,
                100.0,
                origin_x=78.0,
                direction=(math.cos(math.radians(20)), math.sin(math.radians(20))),
            ),
        ]
    )

    assert small.text == "AB"
    assert large.text == "A\nB"


def test_generated_space_keeps_the_direction() -> None:
    page = page_text(
        [
            rec(0, "A", 300.0, 100.0, origin_x=300.0, direction=(0.0, -1.0)),
            rec(1, 0x20, 300.0, 90.0, origin_x=300.0, generated=True),
            rec(2, "B", 300.0, 80.0, origin_x=300.0, direction=(0.0, -1.0)),
        ]
    )

    assert page.text == "A B"
