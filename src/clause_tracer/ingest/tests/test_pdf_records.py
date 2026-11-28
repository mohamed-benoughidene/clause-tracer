"""One record for each PDFium character (S5-M4-T3)."""

import math
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace

import pypdfium2
import pytest

import clause_tracer.ingest._pdfium as pdfium_module
from clause_tracer.core import UnreadableFileError
from clause_tracer.ingest._pdf_geometry import drawn_size
from clause_tracer.ingest._pdf_model import CharRecord, PageFrame
from clause_tracer.ingest._pdfium import _Doc, open_document, read_page_records
from clause_tracer.ingest.tests.builders.hostile import pdf_dense_text
from clause_tracer.ingest.tests.builders.pdf import (
    PageSpec,
    Text,
    build_pdf,
    huge_matrix_page,
    identity_h_page,
    invisible_mode_page,
    lone_surrogate_page,
    low_alpha_page,
    matrix_scale_page,
    plain_page,
    rotated_page,
    surrogate_pair_page,
    tiny_text_page,
    white_text_page,
)

PAGE_WIDTH = 612.0
PAGE_HEIGHT = 792.0


@contextmanager
def _opened(data: bytes) -> Iterator[_Doc]:
    document = open_document(data)
    try:
        yield document
    finally:
        document.close()


def _records(data: bytes) -> tuple[CharRecord, ...]:
    with _opened(data) as document:
        _frame, records = read_page_records(document, 1)
    return records


def _drawn(records: tuple[CharRecord, ...]) -> tuple[CharRecord, ...]:
    """The records of real characters: PDFium's generated ones left out."""
    return tuple(record for record in records if not record.generated)


def _codes(records: tuple[CharRecord, ...]) -> str:
    return "".join(chr(record.code) for record in records)


def _reason(error: UnreadableFileError) -> object:
    return error.context["reason"]


def test_drawn_size() -> None:
    assert drawn_size(1.0, 10.0, 0.0, 0.0, 10.0) == 10.0
    assert drawn_size(10.0, 1.0, 0.0, 0.0, 1.0) == 10.0


def test_plain_text_records() -> None:
    built = plain_page(["Hello"])

    records = _records(built.data)

    assert len(records) == 5
    assert _codes(records) == "Hello"
    for index, (record, placed) in enumerate(zip(records, built.placed, strict=True)):
        assert record.index == index
        assert record.page == 1
        assert record.generated is False
        assert record.hyphen is False
        assert record.unicode_error is False
        assert record.render_mode == 0
        assert record.fill == (0, 0, 0, 255)
        assert record.size == pytest.approx(10.0)
        assert record.box.x0 == pytest.approx(placed.x, abs=1.5)
        assert 0.0 <= record.box.x0 <= record.box.x1 <= PAGE_WIDTH
        assert 0.0 <= record.box.top <= record.box.bottom <= PAGE_HEIGHT
        assert record.origin_y == pytest.approx(PAGE_HEIGHT - placed.baseline)


def test_white_fill() -> None:
    records = _records(white_text_page().data)

    white = tuple(record for record in records if record.fill == (255, 255, 255, 255))

    assert _codes(white) == "White hidden line."
    assert all(record.code != 0x20 or not record.generated for record in white)


def test_tiny_size() -> None:
    records = _records(tiny_text_page().data)

    assert _codes(records) == "Tiny line."
    assert all(record.size == pytest.approx(1.0) for record in records)


def test_matrix_scale_gives_drawn_size() -> None:
    records = _records(matrix_scale_page().data)

    assert len(records) == 1
    assert records[0].size == pytest.approx(10.0)


def test_invisible_mode() -> None:
    records = _records(invisible_mode_page().data)

    assert _codes(_drawn(records)) == "Invisible line."
    assert all(record.render_mode == 3 for record in _drawn(records))


def test_alpha() -> None:
    records = _records(low_alpha_page().data)

    assert all(abs(record.fill[3] - 13) <= 1 for record in _drawn(records))


def test_generated_flags() -> None:
    items = (
        Text(x=72.0, baseline=720.0, text="Hello"),
        Text(x=150.0, baseline=720.0, text="World"),
        Text(x=72.0, baseline=700.0, text="Next"),
    )

    records = _records(build_pdf([PageSpec(items=items)]).data)
    generated = tuple(record for record in records if record.generated)

    assert sorted(record.code for record in generated) == [0x0A, 0x0D, 0x20]


def test_hyphen_flag() -> None:
    records = _records(plain_page(["exam-", "ple"]).data)
    hyphen = tuple(record for record in records if record.hyphen)

    assert len(hyphen) == 1
    assert hyphen[0].code == 2


def test_unicode_error_flag() -> None:
    records = _records(identity_h_page().data)

    assert _codes(records) == "AB"
    assert all(record.unicode_error is True for record in records)


def test_astral_character() -> None:
    records = _records(surrogate_pair_page().data)

    assert [record.code for record in records] == [0x78, 0xD83D, 0xDE00, 0x79]
    high, low = records[1], records[2]
    assert high.box == low.box
    assert high.obj == low.obj
    assert high.unicode_error is False
    assert low.unicode_error is False


def test_lone_surrogate_record() -> None:
    records = _records(lone_surrogate_page().data)

    assert [record.code for record in records] == [0x78, 0xD800, 0x79]


def test_huge_matrix_is_refused() -> None:
    with _opened(huge_matrix_page().data) as document, pytest.raises(UnreadableFileError) as raised:
        read_page_records(document, 1)

    assert _reason(raised.value) == "pdf_geometry_invalid"
    assert raised.value.context["page"] == 1


def test_non_finite_frame_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    def not_finite(page_raw: object) -> PageFrame:
        return PageFrame(x0=0.0, y0=0.0, x1=math.nan, y1=792.0, rotation=0)

    monkeypatch.setattr(pdfium_module, "page_frame", not_finite)

    with _opened(plain_page(["Hi"]).data) as document, pytest.raises(UnreadableFileError) as raised:
        read_page_records(document, 1)

    assert _reason(raised.value) == "pdf_geometry_invalid"
    assert raised.value.context["page"] == 1


def test_page_is_closed_when_the_frame_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    def not_finite(page_raw: object) -> PageFrame:
        return PageFrame(x0=0.0, y0=0.0, x1=math.nan, y1=792.0, rotation=0)

    closed: list[object] = []
    original_close = pypdfium2.PdfPage.close

    def recording_close(page: object) -> None:
        closed.append(page)
        original_close(page)

    monkeypatch.setattr(pdfium_module, "page_frame", not_finite)
    monkeypatch.setattr(pypdfium2.PdfPage, "close", recording_close)

    with _opened(plain_page(["Hi"]).data) as document:
        with pytest.raises(UnreadableFileError):
            read_page_records(document, 1)
        assert len(closed) == 1


def _without_addresses(
    read: tuple[PageFrame, tuple[CharRecord, ...]],
) -> tuple[PageFrame, tuple[CharRecord, ...], int]:
    """One read of a page, with its count of text objects in place of their addresses.

    `obj` is the address of a PDFium object. It tells objects apart within one
    read, and a later read of the page may get another address.
    """
    frame, records = read
    objects = len({record.obj for record in records})
    return frame, tuple(replace(record, obj=0) for record in records), objects


def test_page_is_closed() -> None:
    with _opened(plain_page(["Hello"]).data) as document:
        first = read_page_records(document, 1)
        second = read_page_records(document, 1)

    assert _without_addresses(first) == _without_addresses(second)


def test_records_follow_stream_order() -> None:
    items = (
        Text(x=72.0, baseline=600.0, text="one"),
        Text(x=72.0, baseline=650.0, text="two"),
        Text(x=72.0, baseline=700.0, text="three"),
    )

    lines = _records(build_pdf([PageSpec(items=items)]).data)

    assert _codes(_drawn(lines)) == "onetwothree"
    # A rotated page keeps the order of the content stream: a known limit.
    assert _codes(_records(rotated_page(90).data)) == "Rotated page."


@pytest.mark.timing
def test_records_per_page_cost() -> None:
    data = pdf_dense_text(1, 8_000)

    with _opened(data) as document:
        read_page_records(document, 1)
        started = time.monotonic()
        for _ in range(20):
            read_page_records(document, 1)
        mean = (time.monotonic() - started) / 20

    print(f"records per page: {mean * 1000:.1f} ms")
    assert mean < 2.0
