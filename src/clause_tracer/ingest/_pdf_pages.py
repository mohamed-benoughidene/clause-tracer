"""The page checks of the PDF reader, pure over records (S5-M4-T5)."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from clause_tracer.core import PageBox, Span, fold_for_matching
from clause_tracer.ingest._pdf_model import CharRecord
from clause_tracer.ingest._pdf_text import PageText
from clause_tracer.ingest._thresholds import (
    FURNITURE_BAND,
    FURNITURE_MIN_PAGES,
    FURNITURE_PAGE_SHARE,
    LINE_GAP_FACTOR,
    SCANNED_MAX_READABLE,
    UNDECODABLE_PAGE_RATIO,
)


def undecodable_pages(pages: Sequence[PageText]) -> tuple[int, ...]:
    """Return the pages whose unreadable characters are more than one in twenty.

    A character counts when it is not white space and lies in one of the
    page's undecodable spans. A page with no character other than white
    space is never in the result.
    """
    found: list[int] = []
    for number, page in enumerate(pages, start=1):
        unreadable: set[int] = set()
        for span in page.undecodable:
            unreadable.update(range(span.start, span.end))
        total = 0
        bad = 0
        for index, character in enumerate(page.text):
            if character.isspace():
                continue
            total += 1
            if index in unreadable:
                bad += 1
        if total and bad / total > UNDECODABLE_PAGE_RATIO:
            found.append(number)
    return tuple(found)


_INVISIBLE_RENDER_MODE: Final[int] = 3


def readable_count(records: Sequence[CharRecord], page_text: PageText) -> int:
    """Count the characters a reader can read, for the scanned-page rule.

    A character counts when it is not white space, not generated, not in
    an undecodable span, and not drawn in the invisible render mode.
    """
    unreadable: set[int] = set()
    for span in page_text.undecodable:
        unreadable.update(range(span.start, span.end))
    total = 0
    for index, character in enumerate(page_text.text):
        if character.isspace() or index in unreadable:
            continue
        position = page_text.record_of_char[index]
        if position is None:
            continue
        record = records[position]
        if record.generated or record.render_mode == _INVISIBLE_RENDER_MODE:
            continue
        total += 1
    return total


def scanned_pages(readable: Sequence[int], has_image: Sequence[bool]) -> tuple[int, ...]:
    """Return the pages with a picture and fewer than 50 readable characters."""
    return tuple(
        number
        for number, (count, image) in enumerate(zip(readable, has_image, strict=True), start=1)
        if image and count < SCANNED_MAX_READABLE
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class FurnitureLine:
    """One line of a page, with its page-local offsets and its box."""

    text: str
    start: int
    end: int
    top: float
    bottom: float


@dataclass(frozen=True, slots=True, kw_only=True)
class FurniturePage:
    """One page for the furniture rule: its height and its lines."""

    page: int
    height: float
    lines: tuple[FurnitureLine, ...]


_DIGITS: Final[re.Pattern[str]] = re.compile(r"\d+")


def _text_lines(text: str) -> tuple[tuple[int, int], ...]:
    """Split the text at each line break, as offsets."""
    spans: list[tuple[int, int]] = []
    start = 0
    for end, character in enumerate(text):
        if character == "\n":
            spans.append((start, end))
            start = end + 1
    spans.append((start, len(text)))
    return tuple(spans)


def _boxes(page_text: PageText, start: int, end: int) -> tuple[PageBox, ...]:
    """The boxes of the glyphs between two offsets, in text order."""
    found: list[PageBox] = []
    for index in range(start, end):
        entry = page_text.char_map[index]
        if entry is not None:
            found.append(page_text.glyphs[entry].box)
    return tuple(found)


def _segments(page_text: PageText, start: int, end: int) -> tuple[tuple[int, int], ...]:
    """Split one text line where the gap is wider than three glyph heights."""
    segments: list[tuple[int, int]] = []
    segment_start = start
    previous: PageBox | None = None
    for index in range(start, end):
        entry = page_text.char_map[index]
        if entry is None:
            continue
        box = page_text.glyphs[entry].box
        if previous is not None:
            gap = box.x0 - previous.x1
            larger = max(box.bottom - box.top, previous.bottom - previous.top)
            if gap > LINE_GAP_FACTOR * larger:
                segments.append((segment_start, index))
                segment_start = index
        previous = box
    segments.append((segment_start, end))
    return tuple(segments)


def furniture_lines(page_text: PageText) -> tuple[FurnitureLine, ...]:
    """Return the lines of a page, split where a wide gap separates two items."""
    lines: list[FurnitureLine] = []
    for start, end in _text_lines(page_text.text):
        for segment_start, segment_end in _segments(page_text, start, end):
            boxes = _boxes(page_text, segment_start, segment_end)
            if not boxes:
                continue
            lines.append(
                FurnitureLine(
                    text=page_text.text[segment_start:segment_end],
                    start=segment_start,
                    end=segment_end,
                    top=min(box.top for box in boxes),
                    bottom=max(box.bottom for box in boxes),
                )
            )
    return tuple(lines)


def _in_band(line: FurnitureLine, height: float) -> bool:
    in_top_band = line.bottom <= FURNITURE_BAND * height
    in_bottom_band = line.top >= (1 - FURNITURE_BAND) * height
    return in_top_band or in_bottom_band


def _key(text: str) -> str:
    """The folded line, with each run of digits replaced by one `#`."""
    return _DIGITS.sub("#", fold_for_matching(text).text).strip()


def find_furniture(pages: Sequence[FurniturePage]) -> tuple[tuple[int, int, int], ...]:
    """Return `(page, start, end)` for every line that repeats in a band."""
    if len(pages) < FURNITURE_MIN_PAGES:
        return ()
    page_numbers: dict[str, set[int]] = {}
    candidates: list[tuple[int, FurnitureLine, str]] = []
    for page in pages:
        for line in page.lines:
            if not _in_band(line, page.height):
                continue
            key = _key(line.text)
            if not key:
                continue
            page_numbers.setdefault(key, set()).add(page.page)
            candidates.append((page.page, line, key))
    share = FURNITURE_PAGE_SHARE * len(pages)
    furniture = {
        key
        for key, numbers in page_numbers.items()
        if len(numbers) >= share and len(numbers) >= FURNITURE_MIN_PAGES
    }
    return tuple((page, line.start, line.end) for page, line, key in candidates if key in furniture)


def furniture_spans(
    triples: Sequence[tuple[int, int, int]], page_starts: Sequence[int]
) -> tuple[Span, ...]:
    """Turn the triples into document spans, sorted by start.

    `page_starts` holds the start offset of each page, in page order.
    """
    spans = (
        Span(start=page_starts[page - 1] + start, end=page_starts[page - 1] + end)
        for page, start, end in triples
    )
    return tuple(sorted(spans, key=lambda span: (span.start, span.end)))
