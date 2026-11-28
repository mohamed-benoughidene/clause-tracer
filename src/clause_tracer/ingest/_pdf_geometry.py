"""The one coordinate function of a PDF page (S5-M4-T2).

A `PageFrame` is the bounding box PDFium gives, in PDF user space with a
bottom-left origin. A `Page` and every `PageBox` are in the page as it is
shown: after rotation and inside that box, with a top-left origin. The
screen only scales points to pixels.
"""

import math
from typing import Final

from clause_tracer.core import PageBox
from clause_tracer.ingest._pdf_model import PageFrame

BAD_ROTATION: Final[str] = "ingest: rotation must be 0, 90, 180 or 270"


def _checked(frame: PageFrame) -> None:
    if frame.rotation not in (0, 90, 180, 270):
        raise ValueError(BAD_ROTATION)


def shown_size(frame: PageFrame) -> tuple[float, float]:
    """Return the width and height of the page as it is shown."""
    _checked(frame)
    width = frame.x1 - frame.x0
    height = frame.y1 - frame.y0
    if frame.rotation in (90, 270):
        return height, width
    return width, height


def to_shown_point(frame: PageFrame, x: float, y: float) -> tuple[float, float]:
    """Convert one point in PDF user space to the shown page."""
    _checked(frame)
    width = frame.x1 - frame.x0
    height = frame.y1 - frame.y0
    u = x - frame.x0
    v = y - frame.y0
    if frame.rotation == 0:
        return u, height - v
    if frame.rotation == 90:
        return v, u
    if frame.rotation == 180:
        return width - u, v
    return height - v, width - u


def to_shown_box(
    frame: PageFrame,
    page: int,
    *,
    left: float,
    bottom: float,
    right: float,
    top: float,
) -> PageBox:
    """Convert two opposite corners to a box in the shown page.

    The corners arrive in the order of `FPDFText_GetCharBox` after
    unpacking: left, right, bottom and top. They may come in any order.
    """
    first = to_shown_point(frame, left, bottom)
    second = to_shown_point(frame, right, top)
    horizontal = (first[0], second[0])
    vertical = (first[1], second[1])
    return PageBox(
        page=page,
        x0=min(horizontal),
        top=min(vertical),
        x1=max(horizontal),
        bottom=max(vertical),
    )


def drawn_size(font_size: float, a: float, b: float, c: float, d: float) -> float:
    """Return the size a character is drawn at, from the text matrix scale."""
    return font_size * math.sqrt(abs(a * d - b * c))


def to_shown_direction(frame: PageFrame, a: float, b: float) -> tuple[float, float]:
    """Convert one text-space direction to a unit vector in the shown page.

    The vector points along the text's x axis, with y pointing down. A
    length of zero, or one that is not finite, gives upright text.
    """
    zero = to_shown_point(frame, frame.x0, frame.y0)
    tip = to_shown_point(frame, frame.x0 + a, frame.y0 + b)
    dx = tip[0] - zero[0]
    dy = tip[1] - zero[1]
    length = math.hypot(dx, dy)
    if length == 0 or not math.isfinite(length):
        return 1.0, 0.0
    return dx / length, dy / length
