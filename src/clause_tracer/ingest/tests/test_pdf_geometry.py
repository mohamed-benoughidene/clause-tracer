"""The one coordinate function, checked against the render (S5-M4-T2)."""

import io
from collections.abc import Iterator
from contextlib import contextmanager

import pikepdf
import pypdfium2
import pytest

from clause_tracer.core import PageBox
from clause_tracer.ingest._pdf_geometry import (
    shown_size,
    to_shown_box,
    to_shown_direction,
    to_shown_point,
)
from clause_tracer.ingest._pdf_model import PageFrame
from clause_tracer.ingest._pdfium import _Doc, open_document, page_frame
from clause_tracer.ingest.tests.builders.pdf import PageSpec, Pic, build_pdf

FRAME = PageFrame(x0=50.0, y0=40.0, x1=450.0, y1=340.0, rotation=0)
SQUARE_X = 100.0
SQUARE_Y = 100.0
SQUARE_SIDE = 20.0
BOX_WIDTH = 400.0
BOX_HEIGHT = 300.0


def _frame(rotation: int) -> PageFrame:
    return PageFrame(x0=50.0, y0=40.0, x1=450.0, y1=340.0, rotation=rotation)


@contextmanager
def _opened(data: bytes) -> Iterator[_Doc]:
    document = open_document(data)
    try:
        yield document
    finally:
        document.close()


def _square_page(rotation: int, crop: tuple[float, float, float, float] | None) -> bytes:
    size = (400.0, 300.0) if crop is None else (500.0, 400.0)
    spec = PageSpec(
        width=size[0],
        height=size[1],
        items=(Pic(x=SQUARE_X, y=SQUARE_Y, width=SQUARE_SIDE, height=SQUARE_SIDE, grey=0),),
        rotate=rotation,
        crop=crop,
    )
    return build_pdf([spec]).data


def _inherit_crop(data: bytes, crop: tuple[float, float, float, float]) -> bytes:
    """Put the crop box on the pages node, where a page inherits it."""
    pdf = pikepdf.open(io.BytesIO(data))
    try:
        pdf.Root.Pages.CropBox = pikepdf.Array(crop)
        output = io.BytesIO()
        pdf.save(output)
        return output.getvalue()
    finally:
        pdf.close()


def _dark_box(bitmap: pypdfium2.PdfBitmap) -> tuple[int, int, int, int]:
    pixels = bitmap.buffer
    columns: list[int] = []
    rows: list[int] = []
    for y in range(bitmap.height):
        start = y * bitmap.stride
        for x in range(bitmap.width):
            if pixels[start + x] < 128:
                columns.append(x)
                rows.append(y)
    assert columns, "the page has no dark pixel"
    return min(columns), min(rows), max(columns) + 1, max(rows) + 1


def test_point_rotation_0() -> None:
    assert to_shown_point(FRAME, 50.0, 40.0) == (0.0, 300.0)


def test_point_rotation_90() -> None:
    assert to_shown_point(_frame(90), 50.0, 40.0) == (0.0, 0.0)


def test_point_rotation_180() -> None:
    assert to_shown_point(_frame(180), 50.0, 40.0) == (400.0, 0.0)


def test_point_rotation_270() -> None:
    assert to_shown_point(_frame(270), 50.0, 40.0) == (300.0, 400.0)


def test_shown_size() -> None:
    assert shown_size(FRAME) == (BOX_WIDTH, BOX_HEIGHT)
    assert shown_size(_frame(180)) == (BOX_WIDTH, BOX_HEIGHT)
    assert shown_size(_frame(90)) == (BOX_HEIGHT, BOX_WIDTH)
    assert shown_size(_frame(270)) == (BOX_HEIGHT, BOX_WIDTH)


def test_box_is_normalised() -> None:
    normal = to_shown_box(FRAME, 1, left=100.0, bottom=120.0, right=140.0, top=160.0)
    reversed_corners = to_shown_box(FRAME, 1, left=140.0, bottom=160.0, right=100.0, top=120.0)

    assert normal == reversed_corners
    assert normal == PageBox(page=1, x0=50.0, top=180.0, x1=90.0, bottom=220.0)


def test_bad_rotation() -> None:
    bad = PageFrame(x0=50.0, y0=40.0, x1=450.0, y1=340.0, rotation=45)

    with pytest.raises(ValueError, match="rotation must be 0, 90, 180 or 270"):
        shown_size(bad)
    with pytest.raises(ValueError, match="rotation must be 0, 90, 180 or 270"):
        to_shown_point(bad, 0.0, 0.0)
    with pytest.raises(ValueError, match="rotation must be 0, 90, 180 or 270"):
        to_shown_box(bad, 1, left=0.0, bottom=0.0, right=1.0, top=1.0)


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
@pytest.mark.parametrize("crop_kind", ["none", "page", "inherited"])
def test_boxes_match_the_render(rotation: int, crop_kind: str) -> None:
    crop = None if crop_kind == "none" else (50.0, 40.0, 450.0, 340.0)
    data = _square_page(rotation, crop if crop_kind == "page" else None)
    if crop_kind == "inherited":
        assert crop is not None
        data = _inherit_crop(data, crop)

    with _opened(data) as document:
        page = document.load_page(1)
        frame = page_frame(page.raw)
        bitmap = page.render(scale=1, grayscale=True)
        try:
            dark = _dark_box(bitmap)
            render_size = (bitmap.width, bitmap.height)
        finally:
            bitmap.close()

    box = to_shown_box(
        frame,
        1,
        left=SQUARE_X,
        bottom=SQUARE_Y,
        right=SQUARE_X + SQUARE_SIDE,
        top=SQUARE_Y + SQUARE_SIDE,
    )

    assert (box.x0, box.top, box.x1, box.bottom) == pytest.approx(dark, abs=1.5)
    assert shown_size(frame) == render_size


def test_shown_direction_follows_the_rotation() -> None:
    expected = {0: (1.0, 0.0), 90: (0.0, 1.0), 180: (-1.0, 0.0), 270: (0.0, -1.0)}

    for rotation, direction in expected.items():
        assert to_shown_direction(_frame(rotation), 1.0, 0.0) == pytest.approx(direction)


def test_shown_direction_of_a_zero_vector_is_upright() -> None:
    assert to_shown_direction(FRAME, 0.0, 0.0) == (1.0, 0.0)
