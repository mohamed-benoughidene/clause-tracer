"""The canonical text of a PDF page, pure code over records (S5-M4-T4).

The text is built from each record's code, never from `get_text_range`.
A line break comes from a baseline that moved, a ligature is one glyph,
and a character whose code cannot be read is written as U+FFFD and
counted in an undecodable span. A generated character is PDFium's own:
a space is written with no glyph, a CR or LF is dropped.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from clause_tracer.core import Glyph, PageBox, Span
from clause_tracer.ingest._pdf_model import CharRecord
from clause_tracer.ingest._thresholds import DIRECTION_BREAK_DEGREES, LINE_BREAK_RATIO

REPLACEMENT_CHARACTER: Final[str] = "\ufffd"
_UNDECODABLE_CODES: Final[frozenset[int]] = frozenset({0x0000, 0xFFFD})
_NONCHARACTER_BLOCK: Final[range] = range(0xFDD0, 0xFDF0)
_TAB: Final[int] = 0x09
_CR: Final[int] = 0x0D
_LF: Final[int] = 0x0A
_SPACE: Final[int] = 0x20
_HIGH_SURROGATES: Final[range] = range(0xD800, 0xDC00)
_LOW_SURROGATES: Final[range] = range(0xDC00, 0xE000)
_TURN_COSINE: Final[float] = math.cos(math.radians(DIRECTION_BREAK_DEGREES))


@dataclass(frozen=True, slots=True, kw_only=True)
class PageText:
    """One page's text, its glyphs and its page-local spans."""

    text: str
    char_map: tuple[int | None, ...]
    glyphs: tuple[Glyph, ...]
    undecodable: tuple[Span, ...]
    record_of_char: tuple[int | None, ...]


def _is_control(code: int) -> bool:
    """True for a control character other than a tab."""
    return (code < 0x20 or 0x7F <= code <= 0x9F) and code != _TAB


def _is_undecodable_code(code: int) -> bool:
    return code in _UNDECODABLE_CODES or _is_control(code) or _is_noncharacter(code)


def _is_noncharacter(code: int) -> bool:
    """True for one of Unicode's 66 noncharacters."""
    return code in _NONCHARACTER_BLOCK or (code & 0xFFFE) == 0xFFFE


def _spans(indices: Sequence[int]) -> tuple[Span, ...]:
    """Merge the text indices of undecodable characters where they touch."""
    spans: list[Span] = []
    for index in sorted(set(indices)):
        if spans and index == spans[-1].end:
            spans[-1] = Span(start=spans[-1].start, end=index + 1)
        else:
            spans.append(Span(start=index, end=index + 1))
    return tuple(spans)


def _paired_low(records: Sequence[CharRecord], position: int) -> int | None:
    """Return the position of the low half that this high half takes."""
    if position + 1 >= len(records):
        return None
    high = records[position]
    low = records[position + 1]
    is_pair = (
        high.code in _HIGH_SURROGATES
        and low.code in _LOW_SURROGATES
        and low.obj == high.obj
        and low.box == high.box
    )
    return position + 1 if is_pair else None


def _astral_code(high: int, low: int) -> str:
    return chr(0x10000 + ((high - 0xD800) << 10) + (low - 0xDC00))


def _starts_a_line(
    record: CharRecord,
    direction: tuple[float, float],
    previous: tuple[float, float, float, float] | None,
) -> bool:
    """True when the character is turned, or moved across its own direction.

    `previous` holds the origin x and y and the direction of the character
    written before. With no previous character there is no line to start.
    """
    if previous is None:
        return False
    origin_x, origin_y, px, py = previous
    dx, dy = direction
    turned = dx * px + dy * py < _TURN_COSINE
    moved = abs((record.origin_y - origin_y) * dx - (record.origin_x - origin_x) * dy) > (
        LINE_BREAK_RATIO * record.size
    )
    return turned or moved


def build_page_text(page: int, records: Sequence[CharRecord]) -> PageText:
    """Build one page's text, glyphs and undecodable spans."""
    characters: list[str] = []
    char_map: list[int | None] = []
    record_of_char: list[int | None] = []
    glyphs: list[Glyph] = []
    undecodable: list[int] = []
    previous: tuple[float, float, float, float] | None = None
    previous_box: PageBox | None = None
    previous_obj: int | None = None
    taken: set[int] = set()

    for position, record in enumerate(records):
        if position in taken:
            continue
        if record.generated and record.code in (_CR, _LF):
            continue

        code = record.code
        low_position = _paired_low(records, position) if code in _HIGH_SURROGATES else None

        text: str
        has_glyph: bool
        is_undecodable: bool
        is_surrogate = code in _HIGH_SURROGATES or code in _LOW_SURROGATES
        is_unreadable_code = is_surrogate or _is_undecodable_code(code)
        if record.generated:
            text = " " if code == _SPACE else chr(code)
            has_glyph = False
            is_undecodable = False
        elif low_position is not None:
            low = records[low_position]
            text = _astral_code(code, low.code)
            is_noncharacter_pair = _is_noncharacter(ord(text))
            if is_noncharacter_pair:
                text = REPLACEMENT_CHARACTER
            has_glyph = True
            is_undecodable = is_noncharacter_pair or record.unicode_error or low.unicode_error
            taken.add(low_position)
        elif record.hyphen:
            text = "-"
            has_glyph = True
            is_undecodable = False
        elif is_unreadable_code:
            text = REPLACEMENT_CHARACTER
            has_glyph = True
            is_undecodable = True
        else:
            text = chr(code)
            has_glyph = True
            is_undecodable = record.unicode_error

        if record.generated and previous is not None:
            direction = previous[2], previous[3]
        else:
            direction = record.direction

        if characters:
            break_before = _starts_a_line(record, direction, previous)
            if break_before:
                characters.append("\n")
                char_map.append(None)
                record_of_char.append(None)
                previous_box = None
                previous_obj = None

        index = len(characters)
        characters.append(text)
        record_of_char.append(None if record.generated else position)
        if is_undecodable:
            undecodable.append(index)
        if has_glyph:
            same_box = previous_box is not None and record.box == previous_box
            same_object = previous_obj == record.obj
            shares_glyph = same_box and same_object and char_map[-1] is not None
            if shares_glyph:
                char_map.append(char_map[-1])
            else:
                char_map.append(len(glyphs))
                glyphs.append(Glyph(page=page, box=record.box))
            previous_box = record.box
            previous_obj = record.obj
        else:
            char_map.append(None)
            previous_box = None
            previous_obj = None
        previous = (record.origin_x, record.origin_y, direction[0], direction[1])

    return PageText(
        text="".join(characters),
        char_map=tuple(char_map),
        glyphs=tuple(glyphs),
        undecodable=_spans(undecodable),
        record_of_char=tuple(record_of_char),
    )


def join_pages(
    pages: Sequence[PageText],
) -> tuple[str, tuple[int | None, ...], tuple[Glyph, ...], tuple[Span, ...]]:
    """Join the pages with one line break between them.

    Glyph indices and spans shift by what came before. Spans that touch
    are merged.
    """
    parts: list[str] = []
    char_map: list[int | None] = []
    glyphs: list[Glyph] = []
    spans: list[Span] = []
    offset = 0
    glyph_offset = 0
    for number, page in enumerate(pages):
        if number:
            parts.append("\n")
            char_map.append(None)
            offset += 1
        parts.append(page.text)
        char_map.extend(None if entry is None else entry + glyph_offset for entry in page.char_map)
        glyphs.extend(page.glyphs)
        spans.extend(
            Span(start=span.start + offset, end=span.end + offset) for span in page.undecodable
        )
        offset += len(page.text)
        glyph_offset += len(page.glyphs)

    merged: list[Span] = []
    for span in sorted(spans, key=lambda item: (item.start, item.end)):
        if merged and span.start <= merged[-1].end:
            merged[-1] = Span(start=merged[-1].start, end=max(merged[-1].end, span.end))
        else:
            merged.append(span)
    return "".join(parts), tuple(char_map), tuple(glyphs), tuple(merged)
