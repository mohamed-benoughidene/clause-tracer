"""Opening a PDF: the errors and the page pre-check (S5-M4-T1)."""

import io
from collections.abc import Iterator
from contextlib import contextmanager

import pikepdf
import pypdfium2
import pypdfium2.raw as raw
import pytest

from clause_tracer.core import EncryptedPdfError, InputTooLargeError, UnreadableFileError
from clause_tracer.ingest._pdfium import _Doc, open_document
from clause_tracer.ingest.limits import MAX_PDF_PAGES
from clause_tracer.ingest.tests.builders.hostile import pdf_many_pages
from clause_tracer.ingest.tests.builders.pdf import PageSpec, Text, build_pdf, plain_page


@contextmanager
def _opened(data: bytes) -> Iterator[_Doc]:
    document = open_document(data)
    try:
        yield document
    finally:
        document.close()


def _reason(error: UnreadableFileError) -> object:
    return error.context["reason"]


def _one_line(text: str) -> bytes:
    return build_pdf([PageSpec(items=(Text(x=72.0, baseline=720.0, text=text),))]).data


def _unknown_security_handler() -> bytes:
    """An encrypted file whose `/Encrypt` names a handler nobody knows."""
    pdf = pikepdf.open(io.BytesIO(plain_page(["Hello"]).data))
    try:
        output = io.BytesIO()
        pdf.save(output, encryption=pikepdf.Encryption(owner="clause-tracer", user="", R=6))
    finally:
        pdf.close()
    encrypted = output.getvalue()
    # pikepdf drops a hand-written `/Encrypt` dictionary on save, so the filter
    # name is replaced in the bytes it wrote. `/Fooooooo` has the length of
    # `/Standard` and names nothing.
    patched = encrypted.replace(b"/Standard", b"/Fooooooo", 1)
    assert patched != encrypted
    return patched


def _extract_bit(data: bytes) -> int:
    document = pypdfium2.PdfDocument(data)
    try:
        return int((raw.FPDF_GetDocPermissions(document.raw) >> 4) & 1)
    finally:
        document.close()


def _text(data: bytes) -> str:
    document = pypdfium2.PdfDocument(data)
    try:
        page = document[0]
        textpage = page.get_textpage()
        try:
            return str(textpage.get_text_range())
        finally:
            textpage.close()
            page.close()
    finally:
        document.close()


def test_opens_a_plain_pdf() -> None:
    with _opened(plain_page(["Hello"]).data) as document:
        assert document.page_count == 1
        assert document.copy_off is False


def test_user_password_raises_encrypted() -> None:
    data = build_pdf([PageSpec()], user_password="x").data

    with pytest.raises(EncryptedPdfError):
        open_document(data)
    with pytest.raises(EncryptedPdfError):
        open_document(data)


def test_owner_password_only_is_read() -> None:
    data = build_pdf(
        [PageSpec(items=(Text(x=72.0, baseline=720.0, text="Hello"),))], copy_off=True
    ).data

    with _opened(data) as document:
        assert document.copy_off is True
        assert document.page_count == 1
    assert _text(data).startswith("Hello")


def test_unknown_security_handler_is_locked() -> None:
    try:
        open_document(_unknown_security_handler())
    except EncryptedPdfError:
        return
    except UnreadableFileError as error:
        if _reason(error) == "pdf_invalid":
            pytest.skip("PDFium reads the unknown handler as a damaged file")
        raise
    pytest.fail("the file opened with an unknown security handler")


def test_garbage_is_invalid() -> None:
    half = plain_page(["Hello"]).data
    for data in (b"%PDF-1.7 garbage", half[: len(half) // 2]):
        with pytest.raises(UnreadableFileError) as raised:
            open_document(data)

        assert _reason(raised.value) == "pdf_invalid"


def test_page_count_precheck(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_if_loaded(self: _Doc, number: int) -> pypdfium2.PdfPage:
        raise AssertionError("a page was loaded before the count was checked")

    monkeypatch.setattr(_Doc, "load_page", fail_if_loaded)

    with pytest.raises(InputTooLargeError) as raised:
        open_document(pdf_many_pages(MAX_PDF_PAGES + 1))

    assert raised.value.context == {"pages": 1001, "limit_pages": 1000}


def test_page_count_at_limit_opens() -> None:
    with _opened(pdf_many_pages(MAX_PDF_PAGES)) as document:
        assert document.page_count == MAX_PDF_PAGES


def test_stale_error_does_not_matter() -> None:
    with pytest.raises(UnreadableFileError):
        open_document(b"%PDF-1.7 garbage")

    data = plain_page(["Hello"]).data
    for _ in range(2):
        with _opened(data) as document:
            assert document.page_count == 1


def test_copy_bit_value() -> None:
    assert _extract_bit(build_pdf([PageSpec()], copy_off=True).data) == 0
    assert _extract_bit(build_pdf([PageSpec()]).data) == 1
