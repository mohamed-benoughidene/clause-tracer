"""The hidden-text checks over PDF records, pure code (S5-M5-T1).

Each check is one function over a `CharRecord`: a drawn size under two
points, the invisible render mode, a box wholly outside the page, and the
fill alpha. `flag_runs` turns a list of flags into runs of the page's text,
and `records_hidden` returns one `HiddenText` for each run and reason.
The contrast check (S5-M5-T2) adds `is_faint`, so a faint character never
has two findings of one reason.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from clause_tracer.core import HiddenReason, HiddenText, Page, PageBox, Span
from clause_tracer.ingest._pdf_model import CharRecord
from clause_tracer.ingest._pdf_text import PageText
from clause_tracer.ingest._pdfium import Bitmap
from clause_tracer.ingest._thresholds import (
    CONTRAST_BOX_PAD_PX,
    CONTRAST_SPREAD_LIMIT,
    OPACITY_LIMIT,
    RENDER_SCALE,
    TINY_FONT_PT,
)

_INVISIBLE_RENDER_MODE: Final[int] = 3
_MAX_CODE_POINT: Final[int] = 0x10FFFF


def layers_hidden(
    page_text: PageText,
    records: Sequence[CharRecord],
    off_names: frozenset[str],
    page_start: int,
) -> tuple[HiddenText, ...]:
    """Return the findings for characters drawn in a layer that is switched off.

    A record is flagged when any name of its layers is in `off_names`. When
    two groups share one name and only one is off, the name counts as off;
    that is a known limit, on the side of more false alarms.
    """
    flags = [any(name in off_names for name in record.layers) for record in records]
    return _findings(page_text, flags, HiddenReason.HIDDEN_LAYER, page_start)


_REASON_ORDER: Final[dict[HiddenReason, int]] = {
    reason: index for index, reason in enumerate(HiddenReason)
}

_TOO_SMALL: Final[str] = "ingest: bitmap is too small for its size"


def contrast_flags(
    bitmap_pixels: bytes,
    width: int,
    height: int,
    stride: int,
    boxes: Sequence[tuple[float, float, float, float]],
    *,
    limit: int,
) -> tuple[bool, ...]:
    """Return, for each box in pixels, whether its contrast spread is under `limit`.

    A box is `(x0, top, x1, bottom)` in pixels. It is clamped to the
    bitmap and rounded outward; a region smaller than 1 by 1 pixels is not
    flagged. Each row is read through `stride`, and its minimum and its
    maximum come from one slice of the bytes. The rows stop at the first
    one whose spread reaches `limit`, because the box cannot be flagged
    after it.
    """
    if stride < width or len(bitmap_pixels) < stride * height:
        raise ValueError(_TOO_SMALL)
    flags: list[bool] = []
    for x0, top, x1, bottom in boxes:
        left = max(0, math.floor(x0))
        right = min(width, math.ceil(x1))
        first_row = max(0, math.floor(top))
        last_row = min(height, math.ceil(bottom))
        if right <= left or last_row <= first_row:
            flags.append(False)
            continue
        lowest = 255
        highest = 0
        for row in range(first_row, last_row):
            start = row * stride + left
            line = bitmap_pixels[start : start + (right - left)]
            lowest = min(lowest, min(line))
            highest = max(highest, max(line))
            if highest - lowest >= limit:
                break
        flags.append(highest - lowest < limit)
    return tuple(flags)


def _pixel_box(box: PageBox) -> tuple[float, float, float, float]:
    """The glyph's box in pixels, widened by `CONTRAST_BOX_PAD_PX` on each side."""
    pad = CONTRAST_BOX_PAD_PX
    return (
        box.x0 * RENDER_SCALE - pad,
        box.top * RENDER_SCALE - pad,
        box.x1 * RENDER_SCALE + pad,
        box.bottom * RENDER_SCALE + pad,
    )


def contrast_hidden(
    page: Page,
    page_text: PageText,
    records: Sequence[CharRecord],
    bitmap: Bitmap | None,
    page_start: int,
) -> tuple[HiddenText, ...]:
    """Return the low-contrast findings of one page.

    A record is flagged when its fill is faint, or when the rendered pixels
    in its box have a contrast spread under `CONTRAST_SPREAD_LIMIT`. Both go
    into one list, so a faint character gives one finding, not two. With no
    bitmap, the faint fill still counts and no rendered check runs. The
    rendered check skips a generated character, white space, a character off
    the page and a tiny one.
    """
    flags = [is_faint(record) for record in records]
    if bitmap is not None:
        positions = [
            position
            for position, record in enumerate(records)
            if _can_flag(record) and not is_off_page(record, page) and not is_tiny(record)
        ]
        boxes = [_pixel_box(records[position].box) for position in positions]
        results = contrast_flags(
            bitmap.pixels,
            bitmap.width,
            bitmap.height,
            bitmap.stride,
            boxes,
            limit=CONTRAST_SPREAD_LIMIT,
        )
        for position, result in zip(positions, results, strict=True):
            if result:
                flags[position] = True
    return _findings(page_text, flags, HiddenReason.LOW_CONTRAST, page_start)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Run:
    """One run of the page's text, with one box for each line it covers."""

    start: int
    end: int
    boxes: tuple[PageBox, ...]


def _is_white_space(code: int) -> bool:
    """True for a code point that `str.isspace` accepts."""
    return code <= _MAX_CODE_POINT and chr(code).isspace()


def _can_flag(record: CharRecord) -> bool:
    """False for a generated character and for white space."""
    return not record.generated and not _is_white_space(record.code)


def is_tiny(record: CharRecord) -> bool:
    """True when the character is drawn under `TINY_FONT_PT` points."""
    return _can_flag(record) and record.size < TINY_FONT_PT


def is_invisible_mode(record: CharRecord) -> bool:
    """True when the character is drawn in render mode 3, which draws nothing."""
    return _can_flag(record) and record.render_mode == _INVISIBLE_RENDER_MODE


def is_faint(record: CharRecord) -> bool:
    """True when the fill alpha is under `OPACITY_LIMIT`."""
    return _can_flag(record) and record.fill[3] < OPACITY_LIMIT


def is_off_page(record: CharRecord, page: Page) -> bool:
    """True when the whole box lies outside the shown page."""
    if not _can_flag(record):
        return False
    box = record.box
    outside_left = box.x1 <= 0.0
    outside_right = box.x0 >= page.width
    outside_top = box.bottom <= 0.0
    outside_bottom = box.top >= page.height
    return outside_left or outside_right or outside_top or outside_bottom


def _lines(text: str, start: int, end: int) -> tuple[tuple[int, int], ...]:
    """Split the text between two offsets at each line break."""
    lines: list[tuple[int, int]] = []
    line_start = start
    for index in range(start, end):
        if text[index] == "\n":
            lines.append((line_start, index))
            line_start = index + 1
    lines.append((line_start, end))
    return tuple(lines)


def _union(boxes: Sequence[PageBox]) -> PageBox:
    """The smallest box that holds every box given."""
    first = boxes[0]
    return PageBox(
        page=first.page,
        x0=min(box.x0 for box in boxes),
        top=min(box.top for box in boxes),
        x1=max(box.x1 for box in boxes),
        bottom=max(box.bottom for box in boxes),
    )


def _run_boxes(page_text: PageText, start: int, end: int) -> tuple[PageBox, ...]:
    """One box for each line of a run: the union of its glyph boxes."""
    boxes: list[PageBox] = []
    for line_start, line_end in _lines(page_text.text, start, end):
        found = [
            page_text.glyphs[entry].box
            for index in range(line_start, line_end)
            if (entry := page_text.char_map[index]) is not None
        ]
        if found:
            boxes.append(_union(found))
    return tuple(boxes)


def _run(page_text: PageText, start: int, end: int) -> _Run:
    return _Run(start=start, end=end, boxes=_run_boxes(page_text, start, end))


def flag_runs(
    page_text: PageText,
    records: Sequence[CharRecord],
    flags: Sequence[bool],
) -> tuple[_Run, ...]:
    """Return the runs of text characters whose record is flagged.

    `flags[k]` is for `records[k]`. White space joins a run when a flagged
    character stands before it and after it with only white space between
    them, so a run goes over a line break. A run never starts or ends with
    white space. `records` is part of the shape the caller passes; the
    mapping from a character to its record is in `page_text`.
    """
    flagged = [
        index
        for index, position in enumerate(page_text.record_of_char)
        if position is not None and flags[position]
    ]
    runs: list[_Run] = []
    run_start: int | None = None
    run_end = 0
    for index in flagged:
        if run_start is None:
            run_start = run_end = index
        elif all(character.isspace() for character in page_text.text[run_end + 1 : index]):
            run_end = index
        else:
            runs.append(_run(page_text, run_start, run_end + 1))
            run_start = run_end = index
    if run_start is not None:
        runs.append(_run(page_text, run_start, run_end + 1))
    return tuple(runs)


def _findings(
    page_text: PageText,
    flags: Sequence[bool],
    reason: HiddenReason,
    page_start: int,
) -> tuple[HiddenText, ...]:
    return tuple(
        HiddenText(
            span=Span(start=run.start + page_start, end=run.end + page_start),
            reason=reason,
            boxes=run.boxes,
        )
        for run in flag_runs(page_text, (), flags)
    )


def records_hidden(
    page: Page,
    page_text: PageText,
    records: Sequence[CharRecord],
    page_start: int,
) -> tuple[HiddenText, ...]:
    """Return the tiny-font, invisible-mode and off-page findings of one page."""
    found = (
        *_findings(
            page_text,
            [is_tiny(record) for record in records],
            HiddenReason.TINY_FONT,
            page_start,
        ),
        *_findings(
            page_text,
            [is_invisible_mode(record) for record in records],
            HiddenReason.INVISIBLE_TEXT,
            page_start,
        ),
        *_findings(
            page_text,
            [is_off_page(record, page) for record in records],
            HiddenReason.OFF_PAGE,
            page_start,
        ),
    )
    return tuple(
        sorted(
            found,
            key=lambda finding: (
                finding.span is None,
                finding.span.start if finding.span is not None else 0,
                _REASON_ORDER[finding.reason],
            ),
        )
    )
