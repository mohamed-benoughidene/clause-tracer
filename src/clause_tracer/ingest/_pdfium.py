"""The one file that calls `pypdfium2` (S5-M4-T1).

Every reader of a page loads it through `_Doc.load_page`, so the bytes
stay alive while PDFium reads them, and the caller closes the document
in a `finally`. The error code of the failed open picks the input error;
`FPDF_GetLastError` is never read, because it can be stale.
"""

import ctypes
from typing import Final

import pypdfium2
import pypdfium2.raw as raw

from clause_tracer.core import EncryptedPdfError, InputTooLargeError, UnreadableFileError
from clause_tracer.ingest._pdf_model import PageFrame
from clause_tracer.ingest.limits import MAX_PDF_PAGES

EXTRACT_PERMISSION: Final[int] = 16
# Bit 5 of the permission flags: the document allows its text to be copied.

_PASSWORD_NEEDED: Final[int] = 4
# FPDF_ERR_PASSWORD: a password opens it; a wrong one cannot be told apart.

_SECURITY_SCHEME: Final[int] = 5
# FPDF_ERR_SECURITY: an unsupported or certificate lock (P15: the locked message).

_DATA_FORMAT: Final[int] = 3
# FPDF_ERR_FORMAT: the bytes are not a PDF, or are damaged.


def _open_error(err_code: int | None) -> EncryptedPdfError | UnreadableFileError:
    """Return the input error for the error code of a failed open."""
    if err_code in (_PASSWORD_NEEDED, _SECURITY_SCHEME):
        return EncryptedPdfError()
    if err_code == _DATA_FORMAT:
        return UnreadableFileError({"reason": "pdf_invalid"})
    return UnreadableFileError({"reason": "pdf_open_failed", "code": err_code or 0})


class _Doc:
    """An open PDF whose bytes are kept alive, and its pages by number."""

    def __init__(self, data: bytes, pdf: pypdfium2.PdfDocument, page_count: int) -> None:
        # `data` is never read: it keeps the buffer that PDFium points into.
        self._data = data
        self._pdf = pdf
        self._page_count = page_count

    @property
    def page_count(self) -> int:
        """The number of pages, read once when the document opened."""
        return self._page_count

    @property
    def copy_off(self) -> bool:
        """True when the document forbids copying its text."""
        permissions = raw.FPDF_GetDocPermissions(self._pdf.raw)
        return bool(permissions & EXTRACT_PERMISSION == 0)

    def load_page(self, number: int) -> pypdfium2.PdfPage:
        """Return the page of a page number that starts at 1."""
        return self._pdf[number - 1]

    def close(self) -> None:
        """Close the document and the pages PDFium still holds."""
        self._pdf.close()


def open_document(data: bytes) -> _Doc:
    """Open a PDF from its bytes, after the page pre-check.

    Input:   the file's bytes.
    Output:  an open `_Doc`; close it in a `finally`.
    Raises:  EncryptedPdfError when a password is needed or the lock is
             unsupported; UnreadableFileError with reason `pdf_invalid` for
             bytes that are not a PDF, or `pdf_open_failed` with the error
             code for any other failure; InputTooLargeError over 1,000 pages.
    Effects: holds the bytes open; no file is read or written.
    """
    try:
        pdf = pypdfium2.PdfDocument(data)
    except pypdfium2.PdfiumError as error:
        raise _open_error(error.err_code) from error
    page_count = len(pdf)
    if page_count > MAX_PDF_PAGES:
        pdf.close()
        raise InputTooLargeError({"pages": page_count, "limit_pages": MAX_PDF_PAGES})
    return _Doc(data, pdf, page_count)


def page_frame(page_raw: object) -> PageFrame:
    """Return the effective page box and the rotation, in PDF user space.

    `FPDF_GetPageBoundingBox` is the media box intersected with the crop
    box, and it follows an inherited box. The crop box alone is not used.
    """
    rectangle = raw.FS_RECTF()
    raw.FPDF_GetPageBoundingBox(page_raw, ctypes.byref(rectangle))
    rotation = int(raw.FPDFPage_GetRotation(page_raw)) * 90
    return PageFrame(
        x0=rectangle.left,
        y0=rectangle.bottom,
        x1=rectangle.right,
        y1=rectangle.top,
        rotation=rotation,
    )
