"""The PDF reader (S5-M4-T8).

`read_pdf_file` reads a PDF with real text into the same `Document` that
the other readers return: the text built from glyphs, the boxes, the
pages, the furniture, the undecodable spans and the scanned pages,
found and flagged, never removed. The hidden-layer findings come here;
the other hidden-text checks join in a later task of milestone 5.
"""

from collections.abc import Callable, Sequence
from typing import Final

from clause_tracer.core import (
    Document,
    FileKind,
    HiddenText,
    InputTooLargeError,
    InputWarning,
    Page,
    ScannedPdfError,
    UnreadableFileError,
)
from clause_tracer.ingest._hidden_pdf import layers_hidden
from clause_tracer.ingest._kind import detect_kind
from clause_tracer.ingest._layers import off_layer_names
from clause_tracer.ingest._pdf_geometry import shown_size
from clause_tracer.ingest._pdf_pages import (
    FurniturePage,
    find_furniture,
    furniture_lines,
    furniture_spans,
    readable_count,
    scanned_pages,
    undecodable_pages,
)
from clause_tracer.ingest._pdf_text import PageText, build_page_text, join_pages
from clause_tracer.ingest._pdfium import (
    _Doc,
    open_document,
    page_has_addition,
    page_has_filled_field,
    page_has_image,
    read_page_records,
)
from clause_tracer.ingest.limits import MAX_FILE_BYTES, MAX_PDF_CHARS, MAX_WORDS, count_words
from clause_tracer.ingest.reading import _build_document
from clause_tracer.ingest.warnings import (
    WARNING_LAYERS_NOT_CHECKED,
    WARNING_PDF_ANNOTATIONS,
    WARNING_PDF_COPY_OFF,
    WARNING_PDF_FORM_FIELDS,
    WARNING_SCANNED_PAGE,
    WARNING_UNDECODABLE_PAGE,
)

PageCallback = Callable[[int | None], None]

_NOT_PDF: Final[str] = "ingest: read_pdf_file reads PDF files only"


def _page_starts(texts: Sequence[PageText]) -> tuple[int, ...]:
    """The start offset of each page in the joined text, in page order."""
    starts: list[int] = []
    offset = 0
    for page in texts:
        starts.append(offset)
        offset += len(page.text) + 1
    return tuple(starts)


def _page_flags(document: _Doc, number: int) -> tuple[bool, bool, bool]:
    """Return the three flags of one page, from one load of it.

    The flags say whether the page draws an image, whether it fills a form
    field, and whether it holds an annotation that is an addition.
    """
    page = document.load_page(number)
    try:
        has_image = page_has_image(page.raw)
        has_filled_field = page_has_filled_field(page.raw, document.form_env)
        has_addition = page_has_addition(page.raw)
        return has_image, has_filled_field, has_addition
    finally:
        page.close()


def read_pdf_file(
    data: bytes,
    *,
    name: str,
    on_page: PageCallback | None = None,
) -> Document:
    """Read a PDF file into a document.

    Input:   the file's bytes, its name, and an optional callback that takes
             each page number as work starts and `None` after the last page.
    Output:  a Document whose text is built from the glyphs, with its
             char_map, glyphs, pages, furniture and undecodable spans, and
             the findings for text in a layer that is switched off.
    Raises:  ValueError when the bytes are not a PDF (a caller bug);
             OldWordFileError for an OLE2 file; InputTooLargeError over
             20 MB, 1,000 pages, 50,000 words or 400,000 characters;
             EmptyInputError when no visible character is present;
             NotTextError for a NUL character; EncryptedPdfError when a
             password is needed; ScannedPdfError when every page is scanned;
             UnreadableFileError when the file is refused, with a reason.
    Effects: none. Does not read or write files (I11). The callback is the
             caller's clock; the reader has none.
    """
    if len(data) > MAX_FILE_BYTES:
        raise InputTooLargeError({"size_bytes": len(data), "limit_bytes": MAX_FILE_BYTES})
    kind = detect_kind(data, name)
    if kind is not FileKind.PDF:
        raise ValueError(_NOT_PDF)

    document = open_document(data)
    try:
        texts: list[PageText] = []
        sizes: list[tuple[float, float]] = []
        readable: list[int] = []
        images: list[bool] = []
        filled: list[bool] = []
        additions: list[bool] = []
        hidden: list[HiddenText] = []
        off_names: frozenset[str] | None = None
        layers_checked = False
        layers_failed = False
        words = 0
        chars = 0
        for number in range(1, document.page_count + 1):
            if on_page is not None:
                on_page(number)
            frame, records = read_page_records(document, number)
            width, height = shown_size(frame)
            has_no_area = width <= 0 or height <= 0
            if has_no_area:
                raise UnreadableFileError({"reason": "page_size_invalid", "page": number})
            page_text = build_page_text(number, records)
            page_start = chars
            if any(record.layers for record in records):
                if not layers_checked:
                    layers_checked = True
                    off_names = off_layer_names(data)
                if off_names is None:
                    layers_failed = True
                else:
                    hidden.extend(layers_hidden(page_text, records, off_names, page_start))
            words += count_words(page_text.text)
            if words > MAX_WORDS:
                raise InputTooLargeError({"words": words, "limit_words": MAX_WORDS})
            chars += len(page_text.text) + (1 if number > 1 else 0)
            if chars > MAX_PDF_CHARS:
                raise InputTooLargeError({"chars": chars, "limit_chars": MAX_PDF_CHARS})
            texts.append(page_text)
            sizes.append((width, height))
            readable.append(readable_count(records, page_text))
            has_image, has_filled_field, has_addition = _page_flags(document, number)
            images.append(has_image)
            filled.append(has_filled_field)
            additions.append(has_addition)
        if on_page is not None:
            on_page(None)

        scanned = scanned_pages(readable, images)
        every_page_is_scanned = document.page_count > 0 and len(scanned) == document.page_count
        if every_page_is_scanned:
            raise ScannedPdfError({"pages": document.page_count})
        undecodable = undecodable_pages(texts)
        form_pages = tuple(number for number, page in enumerate(filled, start=1) if page)
        addition_pages = tuple(number for number, page in enumerate(additions, start=1) if page)
        furniture_pages = tuple(
            FurniturePage(page=number, height=size[1], lines=furniture_lines(text))
            for number, (text, size) in enumerate(zip(texts, sizes, strict=True), start=1)
        )
        furniture = furniture_spans(find_furniture(furniture_pages), _page_starts(texts))
        text, char_map, glyphs, undecodable_spans = join_pages(texts)
        pages = tuple(
            Page(number=number, width=size[0], height=size[1])
            for number, size in enumerate(sizes, start=1)
        )
        copy_off = document.copy_off
    finally:
        document.close()

    warnings: list[InputWarning] = []
    if copy_off:
        warnings.append(InputWarning(code=WARNING_PDF_COPY_OFF, page=None))
    warnings.extend(InputWarning(code=WARNING_UNDECODABLE_PAGE, page=page) for page in undecodable)
    warnings.extend(InputWarning(code=WARNING_SCANNED_PAGE, page=page) for page in scanned)
    warnings.extend(InputWarning(code=WARNING_PDF_FORM_FIELDS, page=page) for page in form_pages)
    warnings.extend(
        InputWarning(code=WARNING_PDF_ANNOTATIONS, page=page) for page in addition_pages
    )
    if layers_failed:
        warnings.append(InputWarning(code=WARNING_LAYERS_NOT_CHECKED, page=None))
    return _build_document(
        data,
        text,
        kind=FileKind.PDF,
        name=name,
        hidden=tuple(hidden),
        extra_warnings=tuple(warnings),
        char_map=char_map,
        glyphs=glyphs,
        pages=pages,
        furniture=furniture,
        undecodable=undecodable_spans,
    )
