"""The one file that calls `pypdfium2` (S5-M4-T1).

Every reader of a page loads it through `_Doc.load_page`, so the bytes
stay alive while PDFium reads them, and the caller closes the document
in a `finally`. The error code of the failed open picks the input error;
`FPDF_GetLastError` is never read, because it can be stale.
"""

import ctypes
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final

import pypdfium2
import pypdfium2.raw as raw

from clause_tracer.core import EncryptedPdfError, InputTooLargeError, UnreadableFileError
from clause_tracer.ingest._pdf_geometry import (
    drawn_size,
    shown_size,
    to_shown_box,
    to_shown_direction,
    to_shown_point,
)
from clause_tracer.ingest._pdf_model import CharRecord, PageFrame
from clause_tracer.ingest._thresholds import MAX_RENDER_PIXELS, RENDER_SCALE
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
    def form_env(self) -> pypdfium2.PdfFormEnv | None:
        """The form environment, or None when the file has no form list."""
        return self._pdf.formenv

    @property
    def copy_off(self) -> bool:
        """True when the document forbids copying its text."""
        permissions = raw.FPDF_GetDocPermissions(self._pdf.raw)
        return bool(permissions & EXTRACT_PERMISSION == 0)

    def load_page(self, number: int) -> pypdfium2.PdfPage:
        """Return the page of a page number that starts at 1.

        Raises: UnreadableFileError with reason `pdf_invalid` and the page
                number when PDFium cannot load the page.
        """
        try:
            return self._pdf[number - 1]
        except pypdfium2.PdfiumError as error:
            raise _invalid_page(number) from error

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
    try:
        pdf.init_forms()
    except pypdfium2.PdfiumError as error:
        pdf.close()
        raise UnreadableFileError({"reason": "pdf_invalid"}) from error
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


def _invalid_page(page: int) -> UnreadableFileError:
    return UnreadableFileError({"reason": "pdf_invalid", "page": page})


def _geometry_error(page: int) -> UnreadableFileError:
    return UnreadableFileError({"reason": "pdf_geometry_invalid", "page": page})


def _finite(values: tuple[float, ...]) -> bool:
    return all(math.isfinite(value) for value in values)


def _frame_is_finite(frame: PageFrame, page: int) -> None:
    if not _finite((frame.x0, frame.y0, frame.x1, frame.y1)):
        raise _geometry_error(page)


def _object_address(text_object: Any) -> int:
    return int(ctypes.cast(text_object, ctypes.c_void_p).value or 0)


def _utf16_out(call: Callable[..., int], *args: Any) -> str | None:
    """Read one UTF-16 string whose call writes the byte length to its last argument."""
    length = ctypes.c_ulong()
    if not call(*args, None, 0, ctypes.byref(length)):
        return None
    if length.value <= 2:
        return ""
    buffer = (ctypes.c_ushort * (length.value // 2))()
    if not call(*args, buffer, length.value, ctypes.byref(length)):
        return None
    decoded = bytes(memoryview(buffer).cast("B")).decode("utf-16-le", errors="replace")
    return decoded.rstrip("\x00")


def _blob_out(call: Callable[..., int], *args: Any) -> bytes | None:
    """Read one blob whose call writes its length, in bytes, to its last argument."""
    length = ctypes.c_ulong()
    if not call(*args, None, 0, ctypes.byref(length)):
        return None
    if length.value == 0:
        return b""
    buffer = (ctypes.c_ubyte * length.value)()
    if not call(*args, buffer, length.value, ctypes.byref(length)):
        return None
    return bytes(buffer)


_LAYER_MARK: Final[str] = "OC"
_LAYER_PARAM: Final[bytes] = b"Name"


def _mark_layers(text_object: Any) -> tuple[str, ...]:
    """Return the names of the optional-content layers of one text object.

    A name is the parameter's stored bytes, decoded one byte to one
    character, so it equals the name `pikepdf` reads from the same bytes.
    A name is a key for matching; it is never shown to a user.
    """
    count = int(raw.FPDFPageObj_CountMarks(text_object))
    if count < 0:
        return ()
    names: list[str] = []
    for index in range(count):
        mark = raw.FPDFPageObj_GetMark(text_object, index)
        if not mark:
            continue
        if _utf16_out(raw.FPDFPageObjMark_GetName, mark) != _LAYER_MARK:
            continue
        layer = _blob_out(raw.FPDFPageObjMark_GetParamBlobValue, mark, _LAYER_PARAM)
        if layer:
            names.append(layer.decode("latin-1"))
    return tuple(names)


def _read_record(
    textpage: object,
    frame: PageFrame,
    page: int,
    index: int,
    render_modes: dict[int, int],
    layer_names: dict[int, tuple[str, ...]],
) -> CharRecord:
    code = int(raw.FPDFText_GetUnicode(textpage, index))
    left, right, bottom, top = (ctypes.c_double() for _ in range(4))
    raw.FPDFText_GetCharBox(
        textpage,
        index,
        ctypes.byref(left),
        ctypes.byref(right),
        ctypes.byref(bottom),
        ctypes.byref(top),
    )
    origin_x, origin_y = ctypes.c_double(), ctypes.c_double()
    raw.FPDFText_GetCharOrigin(textpage, index, ctypes.byref(origin_x), ctypes.byref(origin_y))
    font_size = float(raw.FPDFText_GetFontSize(textpage, index))
    matrix = raw.FS_MATRIX()
    raw.FPDFText_GetMatrix(textpage, index, ctypes.byref(matrix))
    size = drawn_size(font_size, matrix.a, matrix.b, matrix.c, matrix.d)
    # The check runs before `min` and `max` can drop a NaN.
    if not _finite(
        (left.value, right.value, bottom.value, top.value, origin_x.value, origin_y.value, size)
    ):
        raise _geometry_error(page)

    box = to_shown_box(
        frame,
        page,
        left=left.value,
        bottom=bottom.value,
        right=right.value,
        top=top.value,
    )
    shown_origin = to_shown_point(frame, origin_x.value, origin_y.value)
    text_object = raw.FPDFText_GetTextObject(textpage, index)
    address = _object_address(text_object)
    render_mode = render_modes.get(address)
    if render_mode is None:
        render_mode = int(raw.FPDFTextObj_GetTextRenderMode(text_object)) if address else 0
        render_modes[address] = render_mode
    object_layers = layer_names.get(address)
    if object_layers is None:
        object_layers = _mark_layers(text_object) if address else ()
        layer_names[address] = object_layers
    red, green, blue, alpha = (ctypes.c_uint() for _ in range(4))
    raw.FPDFText_GetFillColor(
        textpage,
        index,
        ctypes.byref(red),
        ctypes.byref(green),
        ctypes.byref(blue),
        ctypes.byref(alpha),
    )
    return CharRecord(
        page=page,
        index=index,
        code=code,
        box=box,
        origin_y=shown_origin[1],
        origin_x=shown_origin[0],
        direction=to_shown_direction(frame, matrix.a, matrix.b),
        size=size,
        fill=(red.value, green.value, blue.value, alpha.value),
        render_mode=render_mode,
        generated=bool(raw.FPDFText_IsGenerated(textpage, index)),
        hyphen=bool(raw.FPDFText_IsHyphen(textpage, index)),
        unicode_error=bool(raw.FPDFText_HasUnicodeMapError(textpage, index)),
        obj=address,
        layers=object_layers,
    )


def read_page_records(doc: _Doc, page_number: int) -> tuple[PageFrame, tuple[CharRecord, ...]]:
    """Read the frame and one record for each character of a page.

    Input:   the open document and a page number that starts at 1.
    Output:  the page frame and the records, in PDFium's index order.
    Raises:  UnreadableFileError with reason `pdf_geometry_invalid` when a
             frame value, a box, an origin or a drawn size is not finite, or
             with reason `pdf_invalid` and the page number when PDFium cannot
             make the page's text page.
    Effects: none. Closes the text page and the page.
    """
    page = doc.load_page(page_number)
    try:
        frame = page_frame(page.raw)
        _frame_is_finite(frame, page_number)
        try:
            textpage = page.get_textpage()
        except pypdfium2.PdfiumError as error:
            raise _invalid_page(page_number) from error
        try:
            render_modes: dict[int, int] = {}
            layer_names = page_layer_names(page.raw)
            records = tuple(
                _read_record(textpage.raw, frame, page_number, index, render_modes, layer_names)
                for index in range(int(raw.FPDFText_CountChars(textpage.raw)))
            )
        finally:
            textpage.close()
        return frame, records
    finally:
        page.close()


@dataclass(frozen=True, slots=True, kw_only=True)
class Bitmap:
    """A rendered page in greyscale, one byte for each pixel."""

    pixels: bytes
    width: int
    height: int
    stride: int


def render_grey(page_number: int, doc: _Doc) -> Bitmap | None:
    """Render one page in greyscale at `RENDER_SCALE`.

    Input:   the open document and a page number that starts at 1.
    Output:  the pixels, or None when the page at that scale is over
             `MAX_RENDER_PIXELS`, counted in whole pixels, or when PDFium
             cannot render it; such a page is not rendered.
    Raises:  UnreadableFileError with reason `pdf_invalid` and the page
             number when PDFium cannot load the page.
    Effects: none. Closes the bitmap and the page.
    """
    page = doc.load_page(page_number)
    try:
        frame = page_frame(page.raw)
        width, height = shown_size(frame)
        pixels = math.ceil(width * RENDER_SCALE) * math.ceil(height * RENDER_SCALE)
        if pixels > MAX_RENDER_PIXELS:
            return None
        try:
            bitmap = page.render(scale=RENDER_SCALE, grayscale=True, no_smoothtext=True)
        except pypdfium2.PdfiumError:
            return None
        try:
            return Bitmap(
                pixels=bytes(bitmap.buffer),
                width=int(bitmap.width),
                height=int(bitmap.height),
                stride=int(bitmap.stride),
            )
        finally:
            bitmap.close()
    finally:
        page.close()


_IMAGE_OBJECT: Final[int] = 3
_FORM_OBJECT: Final[int] = 5
_MAX_FORM_DEPTH: Final[int] = 8
_MAX_PAGE_OBJECTS: Final[int] = 100_000


def _object_layers(
    obj: Any,
    inherited: tuple[str, ...],
    depth: int,
    budget: list[int],
    found: dict[int, tuple[str, ...]],
) -> None:
    """Record the layer names of an object and, inside its form, of its children."""
    own = _mark_layers(obj)
    names = inherited + tuple(name for name in own if name not in inherited)
    address = _object_address(obj)
    if address:
        found[address] = names
    if int(raw.FPDFPageObj_GetType(obj)) != _FORM_OBJECT or depth > _MAX_FORM_DEPTH:
        return
    for index in range(int(raw.FPDFFormObj_CountObjects(obj))):
        budget[0] -= 1
        if budget[0] < 0:
            return
        _object_layers(raw.FPDFFormObj_GetObject(obj, index), names, depth + 1, budget, found)


def page_layer_names(page_raw: object) -> dict[int, tuple[str, ...]]:
    """Return the layer names that each page object is drawn in.

    A text object inside a form takes the names of the form, then its own,
    and a name that both carry appears once. The walk stops at a depth of 8
    forms and 100,000 objects; an object past a cap keeps only the names it
    carries itself.
    """
    found: dict[int, tuple[str, ...]] = {}
    budget = [_MAX_PAGE_OBJECTS]
    for index in range(int(raw.FPDFPage_CountObjects(page_raw))):
        budget[0] -= 1
        if budget[0] < 0:
            return found
        _object_layers(raw.FPDFPage_GetObject(page_raw, index), (), 1, budget, found)
    return found


def _holds_image(obj: Any, depth: int, budget: list[int]) -> bool:
    kind = int(raw.FPDFPageObj_GetType(obj))
    if kind == _IMAGE_OBJECT:
        return True
    if kind != _FORM_OBJECT or depth > _MAX_FORM_DEPTH:
        return False
    for index in range(int(raw.FPDFFormObj_CountObjects(obj))):
        budget[0] -= 1
        if budget[0] < 0:
            return False
        child = raw.FPDFFormObj_GetObject(obj, index)
        if _holds_image(child, depth + 1, budget):
            return True
    return False


def page_has_image(page_raw: object) -> bool:
    """Return True when the page draws an image, also inside a form object.

    The walk stops at a depth of 8 forms and 100,000 objects. A page that
    goes deeper or has more is treated as having no image, with no error.
    """
    budget = [_MAX_PAGE_OBJECTS]
    for index in range(int(raw.FPDFPage_CountObjects(page_raw))):
        budget[0] -= 1
        if budget[0] < 0:
            return False
        obj = raw.FPDFPage_GetObject(page_raw, index)
        if _holds_image(obj, 1, budget):
            return True
    return False


_VALUE_KEY: Final[bytes] = b"V"
# The key of a form field's value, as PDFium reads it.
_NOT_FILLED: Final[frozenset[str]] = frozenset({"", "Off"})
# The two values that mean the field holds nothing: no text, or a box off.


def _utf16(call: Callable[..., int], *args: Any) -> str:
    """Read one UTF-16 string; the call returns its length in bytes."""
    length = int(call(*args, None, 0))
    if length <= 2:
        return ""
    buffer = (ctypes.c_ushort * (length // 2))()
    call(*args, buffer, length)
    return bytes(memoryview(buffer).cast("B")).decode("utf-16-le", errors="replace").rstrip("\x00")


def page_has_filled_field(page_raw: object, form_env: object) -> bool:
    """Return True when the page draws a form field that holds a value.

    The value is the field's own `/V`, or the value of the form field that
    holds it when the document has a form environment. The text of the field
    is not read. PDFium reads a value held by a parent field only through the
    form environment, which is why both are asked.
    """
    for index in range(int(raw.FPDFPage_GetAnnotCount(page_raw))):
        annot = raw.FPDFPage_GetAnnot(page_raw, index)
        if not annot:
            continue
        try:
            if int(raw.FPDFAnnot_GetSubtype(annot)) != raw.FPDF_ANNOT_WIDGET:
                continue
            if _utf16(raw.FPDFAnnot_GetStringValue, annot, _VALUE_KEY) not in _NOT_FILLED:
                return True
            if form_env is not None:
                handle = form_env.raw  # type: ignore[attr-defined]
                if _utf16(raw.FPDFAnnot_GetFormFieldValue, handle, annot) not in _NOT_FILLED:
                    return True
        finally:
            raw.FPDFPage_CloseAnnot(annot)
    return False


_ANNOTATION_EXEMPT: Final[frozenset[int]] = frozenset(
    {raw.FPDF_ANNOT_WIDGET, raw.FPDF_ANNOT_LINK, raw.FPDF_ANNOT_POPUP}
)
# A form field, a link and the popup of a comment are not additions of their own.


def page_has_addition(page_raw: object) -> bool:
    """Return True when the page draws an annotation that is an addition.

    A form field, a link and a popup are not additions. Nothing of the
    annotation is read: not its contents, its flags or its appearance.
    """
    for index in range(int(raw.FPDFPage_GetAnnotCount(page_raw))):
        annot = raw.FPDFPage_GetAnnot(page_raw, index)
        if not annot:
            continue
        try:
            if int(raw.FPDFAnnot_GetSubtype(annot)) not in _ANNOTATION_EXEMPT:
                return True
        finally:
            raw.FPDFPage_CloseAnnot(annot)
    return False
