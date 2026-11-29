"""The shapes of a PDF page, read from PDFium (S5-M4-T1).

`CharRecord` is one character as PDFium returns it; everything after
`_pdfium.py` is pure code over records. `PageFrame` is the page's
bounding box in PDF user space, with its rotation, before the one
coordinate function turns a point into the shown page.
"""

from dataclasses import dataclass

from clause_tracer.core import PageBox


@dataclass(frozen=True, slots=True, kw_only=True)
class CharRecord:
    """One PDFium character, in index order, in the shown page."""

    page: int
    index: int
    code: int
    box: PageBox
    origin_y: float
    size: float
    fill: tuple[int, int, int, int]
    render_mode: int
    generated: bool
    hyphen: bool
    unicode_error: bool
    obj: int
    origin_x: float = 0.0
    direction: tuple[float, float] = (1.0, 0.0)
    # The names of the layers the character is drawn in, as their stored bytes:
    # keys for matching, never shown to a user.
    layers: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class PageFrame:
    """The bounding box PDFium gives, in PDF user space, and the rotation."""

    x0: float
    y0: float
    x1: float
    y1: float
    rotation: int
