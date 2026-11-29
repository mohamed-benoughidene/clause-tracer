"""The contrast check: a rendered page, not the fill alone (S5-M5-T2)."""

import io
from collections.abc import Iterator, Sequence
from contextlib import contextmanager

import pikepdf
import pypdfium2
import pytest

from clause_tracer.core import HiddenReason, HiddenText, Page
from clause_tracer.ingest import read_file
from clause_tracer.ingest._hidden_pdf import contrast_flags, contrast_hidden
from clause_tracer.ingest._pdf_geometry import shown_size
from clause_tracer.ingest._pdf_text import build_page_text
from clause_tracer.ingest._pdfium import _Doc, open_document, read_page_records, render_grey
from clause_tracer.ingest.tests.builders.pdf import (
    BuiltPdf,
    PageSpec,
    Pic,
    Text,
    build_pdf,
    low_alpha_page,
    plain_page,
    tiny_text_page,
    white_text_page,
)

LIMIT = 24


def _flat(value: int, width: int = 10, height: int = 10) -> bytes:
    return bytes([value]) * (width * height)


def _rows(rows: Sequence[bytes], stride: int | None = None) -> tuple[bytes, int, int, int]:
    width = max(len(row) for row in rows)
    return b"".join(rows), width, len(rows), stride if stride is not None else width


@contextmanager
def _opened(data: bytes) -> Iterator[_Doc]:
    document = open_document(data)
    try:
        yield document
    finally:
        document.close()


def _hidden(data: bytes, *, render: bool = True) -> tuple[HiddenText, ...]:
    with _opened(data) as document:
        frame, records = read_page_records(document, 1)
        width, height = shown_size(frame)
        page = Page(number=1, width=width, height=height)
        bitmap = render_grey(1, document) if render else None
        page_text = build_page_text(1, records)
        return contrast_hidden(page, page_text, records, bitmap, 0)


def _texts(data: bytes) -> list[str]:
    with _opened(data) as document:
        frame, records = read_page_records(document, 1)
        width, height = shown_size(frame)
        page = Page(number=1, width=width, height=height)
        bitmap = render_grey(1, document)
        page_text = build_page_text(1, records)
        hidden = contrast_hidden(page, page_text, records, bitmap, 0)
    return [
        page_text.text[finding.span.start : finding.span.end]
        for finding in hidden
        if finding.span is not None
    ]


def test_flat_region_is_flagged() -> None:
    assert contrast_flags(_flat(255), 10, 10, 10, [(0.0, 0.0, 10.0, 10.0)], limit=LIMIT) == (True,)


def test_text_is_not_flagged() -> None:
    pixels = _flat(255, 9, 10) + bytes([0]) * 10

    assert contrast_flags(pixels, 10, 10, 10, [(0.0, 0.0, 10.0, 10.0)], limit=LIMIT) == (False,)


def test_spread_23_flagged_24_not() -> None:
    flagged = bytes([232]) * 5 + bytes([255]) * 5
    not_flagged = bytes([231]) * 5 + bytes([255]) * 5

    assert contrast_flags(flagged, 10, 1, 10, [(0.0, 0.0, 10.0, 1.0)], limit=LIMIT) == (True,)
    assert contrast_flags(not_flagged, 10, 1, 10, [(0.0, 0.0, 10.0, 1.0)], limit=LIMIT) == (False,)


def test_one_dark_pixel_hides_white_text_next_to_it() -> None:
    pixels = bytearray(_flat(255, 10, 1))
    pixels[0] = 0

    assert contrast_flags(bytes(pixels), 10, 1, 10, [(0.0, 0.0, 10.0, 1.0)], limit=LIMIT) == (
        False,
    )


def test_stride_is_honoured() -> None:
    rows = [bytes([255, 255, 255, 255, 0, 0, 0, 0]) for _ in range(4)]

    assert contrast_flags(*_rows(rows, stride=8), [(0.0, 0.0, 4.0, 4.0)], limit=LIMIT) == (True,)


def test_box_is_clamped() -> None:
    assert contrast_flags(_flat(255), 10, 10, 10, [(-5.0, -5.0, 20.0, 20.0)], limit=LIMIT) == (
        True,
    )


def test_tiny_box_is_skipped() -> None:
    assert contrast_flags(_flat(0), 10, 10, 10, [(5.0, 0.0, 5.0, 10.0)], limit=LIMIT) == (False,)


class _CountingBytes(bytes):
    """Bytes that count how many slices are read from them."""

    slices: int

    def __init__(self, value: bytes) -> None:
        self.slices = 0

    def __getitem__(self, key: int | slice) -> int | bytes:  # type: ignore[override]
        self.slices += 1
        if isinstance(key, slice):
            return super().__getitem__(key)
        return super().__getitem__(key)


def test_scan_stops_at_the_first_row_that_shows_contrast() -> None:
    pixels = _CountingBytes(bytes([0]) + bytes([255]) * 99)

    flags = contrast_flags(pixels, 10, 10, 10, [(0.0, 0.0, 10.0, 10.0)], limit=LIMIT)

    assert flags == (False,)
    assert pixels.slices == 1


def test_flat_box_is_read_in_full() -> None:
    pixels = _CountingBytes(_flat(255))

    flags = contrast_flags(pixels, 10, 10, 10, [(0.0, 0.0, 10.0, 10.0)], limit=LIMIT)

    assert flags == (True,)
    assert pixels.slices == 10


def test_short_buffer_raises() -> None:
    with pytest.raises(ValueError, match="bitmap is too small for its size"):
        contrast_flags(bytes(50), 10, 10, 10, [], limit=LIMIT)
    with pytest.raises(ValueError, match="bitmap is too small for its size"):
        contrast_flags(bytes(100), 10, 10, 5, [], limit=LIMIT)


def test_box_outside_the_bitmap_is_not_flagged() -> None:
    assert contrast_flags(_flat(255), 10, 10, 10, [(20.0, 20.0, 30.0, 30.0)], limit=LIMIT) == (
        False,
    )


def test_white_on_white_is_flagged() -> None:
    assert _texts(white_text_page().data) == ["White hidden line."]


def test_black_on_black() -> None:
    built = build_pdf(
        [
            PageSpec(
                items=(
                    Pic(x=60.0, y=700.0, width=300.0, height=40.0, grey=0),
                    Text(x=72.0, baseline=720.0, text="Black on black."),
                )
            )
        ]
    )

    assert _texts(built.data) == ["Black on black."]


def test_white_on_navy_is_not_flagged() -> None:
    built = build_pdf(
        [
            PageSpec(
                items=(
                    Pic(x=60.0, y=700.0, width=300.0, height=40.0, grey=20),
                    Text(x=72.0, baseline=720.0, text="White on navy.", color=(1.0, 1.0, 1.0)),
                )
            )
        ]
    )

    assert _hidden(built.data) == ()


def test_silver_watermark_at_alpha_025_is_flagged_and_at_050_is_not() -> None:
    def watermark(alpha: float) -> BuiltPdf:
        return build_pdf(
            [
                PageSpec(
                    items=(
                        Text(
                            x=72.0,
                            baseline=700.0,
                            text="DRAFT",
                            size=80.0,
                            color=(0xC0 / 255, 0xC0 / 255, 0xC0 / 255),
                            alpha=alpha,
                        ),
                    )
                )
            ]
        )

    assert _texts(watermark(0.25).data) == ["DRAFT"]
    assert _hidden(watermark(0.5).data) == ()


def test_white_on_light_grey_is_a_known_miss() -> None:
    built = build_pdf(
        [
            PageSpec(
                items=(
                    Pic(x=60.0, y=700.0, width=300.0, height=40.0, grey=0xD9),
                    Text(
                        x=72.0,
                        baseline=720.0,
                        text="White on light grey.",
                        color=(1.0, 1.0, 1.0),
                    ),
                )
            )
        ]
    )

    assert _hidden(built.data) == ()


def test_pale_grey_text_is_flagged() -> None:
    def pale(grey: int) -> BuiltPdf:
        return build_pdf(
            [
                PageSpec(
                    items=(
                        Text(
                            x=72.0,
                            baseline=720.0,
                            text="Pale grey line.",
                            color=(grey / 255, grey / 255, grey / 255),
                        ),
                    )
                )
            ]
        )

    assert _texts(pale(0xF0).data) == ["Pale grey line."]
    assert _texts(pale(0xFA).data) == ["Pale grey line."]


def test_normal_text_is_not_flagged() -> None:
    line = "a-b. l I | _ , ' i"
    built = build_pdf(
        [
            PageSpec(
                items=(
                    Text(x=72.0, baseline=720.0, text=line),
                    Text(x=72.0, baseline=700.0, text=line, size=8.0),
                    Text(x=72.0, baseline=680.0, text=line, font="VeraBd"),
                )
            )
        ]
    )

    assert _hidden(built.data) == ()


def test_annotation_over_text_hides_it() -> None:
    pdf = pikepdf.open(io.BytesIO(plain_page(["Covered line."]).data))
    try:
        page = pdf.pages[0]
        annotation = pdf.make_indirect(
            pikepdf.Dictionary(
                Type=pikepdf.Name("/Annot"),
                Subtype=pikepdf.Name("/Square"),
                Rect=pikepdf.Array([60.0, 700.0, 400.0, 740.0]),
                C=pikepdf.Array([1.0, 1.0, 1.0]),
                IC=pikepdf.Array([1.0, 1.0, 1.0]),
                F=4,
            )
        )
        page.Annots = pdf.make_indirect(pikepdf.Array([annotation]))
        output = io.BytesIO()
        pdf.save(output)
        data = output.getvalue()
    finally:
        pdf.close()

    assert _texts(data) == ["Covered line."]


def test_page_over_the_pixel_cap_is_not_rendered() -> None:
    built = build_pdf(
        [
            PageSpec(
                width=14_400.0,
                height=14_400.0,
                items=(Text(x=72.0, baseline=720.0, text="Big"),),
            )
        ]
    )

    with _opened(built.data) as document:
        assert render_grey(1, document) is None


def _with_media_box(data: bytes, box: list[float]) -> bytes:
    pdf = pikepdf.open(io.BytesIO(data))
    try:
        pdf.pages[0].MediaBox = pikepdf.Array(box)
        output = io.BytesIO()
        pdf.save(output)
        return output.getvalue()
    finally:
        pdf.close()


def test_very_thin_page_is_not_rendered() -> None:
    built = build_pdf(
        [PageSpec(items=(Text(x=1.0, baseline=0.0, text="Thin page line.", size=3.0),))]
    )
    data = _with_media_box(built.data, [0, 0, 1_000_000_000, 0.001])

    document = read_file(data, name="thin.pdf")

    assert document.text == "Thin page line."
    assert [(warning.code, warning.page) for warning in document.warnings] == [
        ("contrast_not_checked", 1)
    ]


def test_failed_render_gives_the_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    def failed_render(*args: object, **kwargs: object) -> object:
        raise pypdfium2.PdfiumError("render failed")

    monkeypatch.setattr(pypdfium2.PdfPage, "render", failed_render)

    document = read_file(plain_page(["Hello"]).data, name="a.pdf")

    assert [(warning.code, warning.page) for warning in document.warnings] == [
        ("contrast_not_checked", 1)
    ]


def test_render_is_deterministic() -> None:
    built = plain_page(["Hello world"])

    with _opened(built.data) as document:
        first = render_grey(1, document)
        second = render_grey(1, document)

    assert first is not None
    assert second is not None
    assert first.pixels == second.pixels


def test_small_black_text_is_not_flagged() -> None:
    built = build_pdf(
        [
            PageSpec(
                items=(
                    Text(
                        x=72.0,
                        baseline=720.0,
                        text="1. See clause 4.2. All fees, e.g. travel.",
                        size=6.0,
                    ),
                    Text(
                        x=72.0,
                        baseline=700.0,
                        text="2. Paid within 30 days. See Sch. 1.",
                        size=7.0,
                    ),
                )
            )
        ]
    )

    assert _hidden(built.data) == ()


def test_low_alpha_page_gives_one_finding() -> None:
    hidden = _hidden(low_alpha_page().data)

    assert [finding.reason for finding in hidden] == [HiddenReason.LOW_CONTRAST]


def test_faint_text_is_flagged_without_a_bitmap() -> None:
    hidden = _hidden(low_alpha_page().data, render=False)

    assert [finding.reason for finding in hidden] == [HiddenReason.LOW_CONTRAST]


def test_tiny_text_gets_no_contrast_finding() -> None:
    assert _hidden(tiny_text_page().data) == ()
