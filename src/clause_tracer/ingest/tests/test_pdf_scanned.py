"""Pages with a picture and too few readable characters (S5-M4-T6)."""

import io
import time
from collections.abc import Iterator
from contextlib import contextmanager

import pikepdf

from clause_tracer.ingest._pdf_pages import readable_count, scanned_pages
from clause_tracer.ingest._pdf_text import build_page_text
from clause_tracer.ingest._pdfium import _Doc, open_document, page_has_image, read_page_records
from clause_tracer.ingest.tests.builders.pdf import (
    PageSpec,
    Pic,
    Text,
    blank_page,
    build_pdf,
    left_blank_page,
    scanned_page,
    scanned_with_ocr_layer,
    signature_page,
    white_text_page,
)

LETTERHEAD_FIRST = (
    "Acme Holdings Limited sends this letter to the reader, and keeps a copy in its own files."
)
LETTERHEAD_SECOND = "The terms below apply from the day it arrives until both parties agree."


@contextmanager
def _opened(data: bytes) -> Iterator[_Doc]:
    document = open_document(data)
    try:
        yield document
    finally:
        document.close()


def _has_image(data: bytes) -> bool:
    with _opened(data) as document:
        page = document.load_page(1)
        return page_has_image(page.raw)


def _readable(data: bytes) -> int:
    with _opened(data) as document:
        _frame, records = read_page_records(document, 1)
    return readable_count(records, build_page_text(1, records))


def _form_with_image() -> bytes:
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(612.0, 792.0))
    image = pdf.make_stream(b"\x00\x00\x00\x00")
    image.Type = pikepdf.Name.XObject
    image.Subtype = pikepdf.Name.Image
    image.Width = 2
    image.Height = 2
    image.ColorSpace = pikepdf.Name.DeviceGray
    image.BitsPerComponent = 8
    form = pdf.make_stream(b"q 10 0 0 10 0 0 cm /Im0 Do Q")
    form.Type = pikepdf.Name.XObject
    form.Subtype = pikepdf.Name.Form
    form.BBox = pikepdf.Array([0, 0, 10, 10])
    form.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(Im0=image))
    page.Contents = pdf.make_stream(b"q 1 0 0 1 100 100 cm /Fm0 Do Q")
    page.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(Fm0=form))
    output = io.BytesIO()
    pdf.save(output)
    pdf.close()
    return output.getvalue()


def _inline_image() -> bytes:
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(612.0, 792.0))
    page.Contents = pdf.make_stream(
        b"q 100 0 0 100 100 100 cm BI /W 2 /H 2 /CS /G /BPC 8 ID \x00\x00\x00\x00 EI Q"
    )
    output = io.BytesIO()
    pdf.save(output)
    pdf.close()
    return output.getvalue()


def _deep_forms(depth: int) -> bytes:
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(612.0, 792.0))
    inner: pikepdf.Object | None = None
    for _level in range(depth):
        content = b"q 1 0 0 1 0 0 cm Q" if inner is None else b"q 1 0 0 1 0 0 cm /Next Do Q"
        form = pdf.make_stream(content)
        form.Type = pikepdf.Name.XObject
        form.Subtype = pikepdf.Name.Form
        form.BBox = pikepdf.Array([0, 0, 10, 10])
        if inner is not None:
            form.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(Next=inner))
        inner = pdf.make_indirect(form)
    page.Contents = pdf.make_stream(b"q 1 0 0 1 100 100 cm /Fm0 Do Q")
    page.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(Fm0=inner))
    output = io.BytesIO()
    pdf.save(output)
    pdf.close()
    return output.getvalue()


def _letterhead() -> bytes:
    items = (
        Pic(x=72.0, y=700.0, width=60.0, height=30.0),
        Text(x=72.0, baseline=660.0, text=LETTERHEAD_FIRST),
        Text(x=72.0, baseline=646.0, text=LETTERHEAD_SECOND),
    )
    return build_pdf([PageSpec(items=items)]).data


def test_scanned_needs_an_image_and_few_characters() -> None:
    readable = [0, 49, 50, 0, 49, 50]
    has_image = [True, True, True, False, False, False]

    assert scanned_pages(readable, has_image) == (1, 2)


def test_scan_is_scanned() -> None:
    assert _readable(scanned_page().data) == 0
    assert scanned_pages([0], [_has_image(scanned_page().data)]) == (1,)


def test_blank_page_is_not_scanned() -> None:
    assert _readable(blank_page().data) == 0
    assert _has_image(blank_page().data) is False


def test_left_blank_page_is_not_scanned() -> None:
    assert _readable(left_blank_page().data) == 33
    assert _has_image(left_blank_page().data) is False


def test_signature_page_is_named_scanned() -> None:
    assert _has_image(signature_page().data) is True
    assert scanned_pages([_readable(signature_page().data)], [True]) == (1,)


def test_letterhead_is_not_scanned() -> None:
    data = _letterhead()

    assert _has_image(data) is True
    assert _readable(data) == 132
    assert scanned_pages([132], [True]) == ()


def test_ocr_layer_counts_as_scanned() -> None:
    data = scanned_with_ocr_layer().data

    assert _readable(data) == 0
    assert scanned_pages([0], [_has_image(data)]) == (1,)


def test_image_inside_a_form_object() -> None:
    assert _has_image(_form_with_image()) is True


def test_inline_image() -> None:
    assert _has_image(_inline_image()) is True


def test_white_text_is_readable_here() -> None:
    assert _readable(white_text_page().data) > 0


def test_deep_forms_do_not_hang() -> None:
    data = _deep_forms(20)

    started = time.monotonic()
    has_image = _has_image(data)
    elapsed = time.monotonic() - started

    assert has_image is False
    assert elapsed < 1.0
