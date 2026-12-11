"""Read text, Markdown and pasted text into a Document (Spec 6.1 step 1).

The decoded text is kept unchanged (D1): a byte-order mark, CRLF line ends
and Markdown symbols all stay. A document without glyphs has empty glyph
fields (system design 3.4).
"""

import hashlib
from typing import Final

from clause_tracer.core import (
    Document,
    EmptyInputError,
    FileKind,
    Glyph,
    HiddenReason,
    HiddenText,
    InputTooLargeError,
    InputWarning,
    NotTextError,
    NotUtf8Error,
    Page,
    SideText,
    SourceFile,
    Span,
    TrackedChange,
    find_lookalikes,
)
from clause_tracer.ingest._hidden_items import check_items, item_count
from clause_tracer.ingest._unicode_checks import find_invisible
from clause_tracer.ingest.language import WARNING_NOT_ENGLISH, looks_not_english
from clause_tracer.ingest.limits import MAX_FILE_BYTES, MAX_WORDS, count_words
from clause_tracer.ingest.warnings import WARNING_LOOKALIKE_LETTERS

DOCUMENT_SCHEMA_VERSION: Final[int] = 2

_REASON_ORDER: Final[dict[HiddenReason, int]] = {
    reason: index for index, reason in enumerate(HiddenReason)
}


def _sorted_hidden(hidden: tuple[HiddenText, ...]) -> tuple[HiddenText, ...]:
    """Sort by span start, a span of None last, then by `HiddenReason` order."""
    return tuple(
        sorted(
            hidden,
            key=lambda finding: (
                finding.span is None,
                finding.span.start if finding.span is not None else 0,
                _REASON_ORDER[finding.reason],
            ),
        )
    )


def read_text_file(data: bytes, *, kind: FileKind, name: str) -> Document:
    """Read a text or Markdown file into a document.

    Input:   the file's bytes, its kind (TEXT or MARKDOWN) and its name.
    Output:  a Document whose text is the decoded bytes, character for character.
    Raises:  ValueError for any other kind (a caller bug); InputTooLargeError
             over 20 MB, 50,000 words or 50,000 hidden items; NotUtf8Error for
             bytes that are not strict UTF-8; NotTextError for a NUL character;
             EmptyInputError when the text has no visible character.
    Effects: none. Does not read or write files (I11).
    """

    if kind is not FileKind.TEXT and kind is not FileKind.MARKDOWN:
        raise ValueError("read_text_file reads text and Markdown files only")
    if len(data) > MAX_FILE_BYTES:
        raise InputTooLargeError({"size_bytes": len(data), "limit_bytes": MAX_FILE_BYTES})
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise NotUtf8Error({"byte_offset": error.start}) from error
    return _build_document(data, text, kind=kind, name=name)


def read_pasted_text(text: str) -> Document:
    """Read pasted text into a document.

    Input:   the pasted text.
    Output:  a Document whose text is the input, character for character.
    Raises:  InputTooLargeError over 20 MB in characters or bytes, over
             50,000 words or over 50,000 hidden items; NotUtf8Error for a lone
             surrogate; NotTextError for a NUL character; EmptyInputError when
             the text has no visible character.
    Effects: none. Does not read or write files (I11).
    """

    if len(text) > MAX_FILE_BYTES:
        raise InputTooLargeError({"size_chars": len(text), "limit_bytes": MAX_FILE_BYTES})
    try:
        data = text.encode("utf-8", errors="strict")
    except UnicodeEncodeError as error:
        raise NotUtf8Error({"char_offset": error.start}) from error
    if len(data) > MAX_FILE_BYTES:
        raise InputTooLargeError({"size_bytes": len(data), "limit_bytes": MAX_FILE_BYTES})
    return _build_document(data, text, kind=FileKind.PASTED, name="")


def _build_document(
    data: bytes,
    text: str,
    *,
    kind: FileKind,
    name: str,
    hidden: tuple[HiddenText, ...] = (),
    tracked_changes: tuple[TrackedChange, ...] = (),
    side_text: tuple[SideText, ...] = (),
    extra_warnings: tuple[InputWarning, ...] = (),
    char_map: tuple[int | None, ...] = (),
    glyphs: tuple[Glyph, ...] = (),
    pages: tuple[Page, ...] = (),
    furniture: tuple[Span, ...] = (),
    undecodable: tuple[Span, ...] = (),
) -> Document:
    """Run the NUL, blank and word checks (steps 4, 5 and 6), then build (7).

    The Unicode checks join the hidden findings the reader gives, and the
    whole list is sorted. The findings of the reader are counted against the
    hidden-item limit before the Unicode checks run. The glyph, page,
    furniture and undecodable fields are empty for text and Word files, and
    filled by the PDF reader.
    """

    nul_offset = text.find("\x00")
    if nul_offset != -1:
        raise NotTextError({"char_offset": nul_offset})
    has_no_visible_text = text.replace("\ufeff", "").strip() == ""
    if has_no_visible_text:
        raise EmptyInputError()
    words = count_words(text)
    if words > MAX_WORDS:
        raise InputTooLargeError({"words": words, "limit_words": MAX_WORDS})
    used_items = item_count(hidden)
    check_items(used_items)
    has_lookalike_letters = bool(find_lookalikes(text))
    warnings = (
        *extra_warnings,
        *((InputWarning(code=WARNING_NOT_ENGLISH, page=None),) if looks_not_english(text) else ()),
        *(
            (InputWarning(code=WARNING_LOOKALIKE_LETTERS, page=None),)
            if has_lookalike_letters
            else ()
        ),
    )
    findings = (*hidden, *find_invisible(text, char_map, glyphs, used_items=used_items))
    return Document(
        schema_version=DOCUMENT_SCHEMA_VERSION,
        source=SourceFile(
            name=name,
            kind=kind,
            sha256=hashlib.sha256(data).hexdigest(),
            size=len(data),
        ),
        text=text,
        char_map=char_map,
        glyphs=glyphs,
        pages=pages,
        furniture=furniture,
        hidden=_sorted_hidden(findings),
        undecodable=undecodable,
        tracked_changes=tracked_changes,
        warnings=warnings,
        side_text=side_text,
    )
