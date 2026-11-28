"""The public PDF reader (S5-M4-T8)."""

import pytest

import clause_tracer.ingest._pdfium as pdfium_module
from clause_tracer.core import (
    EmptyInputError,
    EncryptedPdfError,
    FileKind,
    InputTooLargeError,
    InputWarning,
    OldWordFileError,
    Page,
    ScannedPdfError,
    UnreadableFileError,
)
from clause_tracer.ingest import read_file, read_pdf_file, split_clauses
from clause_tracer.ingest._pdf_model import PageFrame
from clause_tracer.ingest.tests.builders.hostile import ole2_bytes, pdf_dense_text
from clause_tracer.ingest.tests.builders.pdf import (
    PageSpec,
    Pic,
    Text,
    build_pdf,
    header_footer_pages,
    ligature_page,
    plain_page,
    scanned_page,
    scanned_with_ocr_layer,
)

FRENCH = (
    "Le présent contrat est conclu entre les parties",
    "pour une durée de deux ans et il est renouvelable.",
)


def _reason(error: UnreadableFileError) -> object:
    return error.context["reason"]


def test_reads_a_plain_pdf() -> None:
    document = read_pdf_file(plain_page(["Hello world."]).data, name="a.pdf")

    assert document.text == "Hello world."
    assert document.source.kind is FileKind.PDF
    assert document.source.name == "a.pdf"
    assert document.pages == (Page(number=1, width=612.0, height=792.0),)
    assert document.warnings == ()
    assert document.hidden == ()
    assert document.tracked_changes == ()
    assert document.side_text == ()


def test_every_shape_field() -> None:
    document = read_pdf_file(header_footer_pages(2).data, name="a.pdf")

    assert len(document.pages) == 2
    assert [page.number for page in document.pages] == [1, 2]
    assert document.furniture == ()
    assert len(document.char_map) == len(document.text)
    assert all(entry is None or entry < len(document.glyphs) for entry in document.char_map)
    for glyph in document.glyphs:
        assert glyph.page == glyph.box.page
    assert {glyph.page for glyph in document.glyphs} == {1, 2}


def test_two_pages_join_with_one_newline() -> None:
    built = build_pdf(
        [
            PageSpec(items=(Text(x=72.0, baseline=720.0, text="One"),)),
            PageSpec(items=(Text(x=72.0, baseline=720.0, text="Two"),)),
        ]
    )

    document = read_pdf_file(built.data, name="a.pdf")

    assert document.text == "One\nTwo"


def test_ligature_page() -> None:
    document = read_pdf_file(ligature_page().data, name="a.pdf")

    assert document.text == "fi"
    assert len(document.glyphs) == 1
    assert document.char_map == (0, 0)


def test_encrypted_file_raises() -> None:
    data = build_pdf([PageSpec()], user_password="x").data

    with pytest.raises(EncryptedPdfError):
        read_pdf_file(data, name="a.pdf")


def test_copy_off_is_read_with_a_warning() -> None:
    data = build_pdf(
        [PageSpec(items=(Text(x=72.0, baseline=720.0, text="Hello world."),))], copy_off=True
    ).data

    document = read_pdf_file(data, name="a.pdf")

    assert document.warnings == (InputWarning(code="pdf_copy_off", page=None),)
    assert document.text == "Hello world."


def test_all_scanned_raises() -> None:
    with pytest.raises(ScannedPdfError) as raised:
        read_pdf_file(scanned_page().data, name="a.pdf")

    assert raised.value.context == {"pages": 1}


def test_mixed_file_names_the_scanned_page() -> None:
    built = build_pdf(
        [
            PageSpec(items=(Text(x=72.0, baseline=720.0, text="Body one."),)),
            PageSpec(items=(Pic(x=0.0, y=0.0, width=612.0, height=792.0),)),
        ]
    )

    document = read_pdf_file(built.data, name="a.pdf")

    assert document.warnings == (InputWarning(code="scanned_page", page=2),)
    assert document.text.startswith("Body one.")


def test_ocr_only_pdf_is_scanned() -> None:
    with pytest.raises(ScannedPdfError):
        read_pdf_file(scanned_with_ocr_layer().data, name="a.pdf")


def test_empty_pdf_raises_empty_input() -> None:
    with pytest.raises(EmptyInputError):
        read_pdf_file(build_pdf([PageSpec()]).data, name="a.pdf")


def test_word_limit_stops_early() -> None:
    data = pdf_dense_text(pages=3, chars_per_page=60_000, word_length=1)
    seen: list[int | None] = []

    with pytest.raises(InputTooLargeError) as raised:
        read_pdf_file(data, name="a.pdf", on_page=seen.append)

    assert raised.value.context["limit_words"] == 50_000
    assert seen == [1, 2]


def test_text_at_the_character_limit_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("clause_tracer.ingest.pdf.MAX_PDF_CHARS", 12)

    document = read_pdf_file(plain_page(["Hello world."]).data, name="a.pdf")

    assert document.text == "Hello world."


def test_text_over_the_character_limit_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("clause_tracer.ingest.pdf.MAX_PDF_CHARS", 11)

    with pytest.raises(InputTooLargeError) as raised:
        read_pdf_file(plain_page(["Hello world."]).data, name="a.pdf")

    assert raised.value.context == {"chars": 12, "limit_chars": 11}


def test_page_break_counts_as_a_character(monkeypatch: pytest.MonkeyPatch) -> None:
    data = build_pdf(
        [
            PageSpec(items=(Text(x=72.0, baseline=720.0, text="Page one."),)),
            PageSpec(items=(Text(x=72.0, baseline=720.0, text="Page two."),)),
        ]
    ).data

    monkeypatch.setattr("clause_tracer.ingest.pdf.MAX_PDF_CHARS", 19)

    assert read_pdf_file(data, name="a.pdf").text == "Page one.\nPage two."

    monkeypatch.setattr("clause_tracer.ingest.pdf.MAX_PDF_CHARS", 18)

    with pytest.raises(InputTooLargeError) as raised:
        read_pdf_file(data, name="a.pdf")

    assert raised.value.context == {"chars": 19, "limit_chars": 18}


def test_on_page_is_called() -> None:
    built = build_pdf(
        [
            PageSpec(items=(Text(x=72.0, baseline=720.0, text="One"),)),
            PageSpec(items=(Text(x=72.0, baseline=720.0, text="Two"),)),
        ]
    )
    seen: list[int | None] = []

    read_pdf_file(built.data, name="a.pdf", on_page=seen.append)

    assert seen == [1, 2, None]


def test_wrong_kind_is_a_caller_bug() -> None:
    with pytest.raises(ValueError, match="reads PDF files only"):
        read_pdf_file(b"Hello world.\n", name="a.txt")


def test_old_word_file_raises() -> None:
    with pytest.raises(OldWordFileError):
        read_pdf_file(ole2_bytes(), name="a.pdf")


def test_read_file_dispatches_pdf() -> None:
    document = read_file(plain_page(["Hello world."]).data, name="a.pdf")

    assert document.source.kind is FileKind.PDF


def test_non_finite_frame_gives_geometry_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    def not_finite(page_raw: object) -> PageFrame:
        return PageFrame(x0=0.0, y0=0.0, x1=float("nan"), y1=792.0, rotation=0)

    monkeypatch.setattr(pdfium_module, "page_frame", not_finite)

    with pytest.raises(UnreadableFileError) as raised:
        read_pdf_file(plain_page(["Hi"]).data, name="a.pdf")

    assert _reason(raised.value) == "pdf_geometry_invalid"
    assert raised.value.context["page"] == 1


def test_not_english_warning() -> None:
    document = read_pdf_file(plain_page(FRENCH).data, name="a.pdf")

    assert document.warnings == (InputWarning(code="not_english", page=None),)


def test_splitter_reads_a_numbered_pdf() -> None:
    data = plain_page(["1. First clause.", "2. Second clause.", "3. Third clause."]).data

    document = read_pdf_file(data, name="a.pdf")

    assert [clause.number for clause in split_clauses(document)] == ["1", "2", "3"]
