"""Read a file of any kind into a Document (S5-M2-T5, S5-M3-T8, S5-M4-T8).

The bytes decide the kind first (S5-M2-T2). A Word package goes to the
Word reader, which checks it before it opens it, and a PDF goes to the
PDF reader. The clock of the page budget is the caller's: only the PDF
reader gets `on_page`.
"""

from collections.abc import Callable

from clause_tracer.core import Document, FileKind, InputTooLargeError
from clause_tracer.ingest._kind import detect_kind
from clause_tracer.ingest.limits import MAX_FILE_BYTES
from clause_tracer.ingest.pdf import read_pdf_file
from clause_tracer.ingest.reading import read_text_file
from clause_tracer.ingest.word import read_word_file


def read_file(
    data: bytes,
    *,
    name: str,
    on_page: Callable[[int | None], None] | None = None,
) -> Document:
    """Read a contract file into a document.

    Input:   the file's bytes, its name, and an optional callback that takes
             each page number as work starts and `None` after the last page.
    Output:  a Document for a text, Markdown, Word or PDF file.
    Raises:  InputTooLargeError over 20 MB; OldWordFileError for an OLE2
             file; the errors of the reader that takes the file.
    Effects: none. Does not read or write files (I11).
    """

    if len(data) > MAX_FILE_BYTES:
        raise InputTooLargeError({"size_bytes": len(data), "limit_bytes": MAX_FILE_BYTES})

    kind = detect_kind(data, name)

    if kind is FileKind.TEXT or kind is FileKind.MARKDOWN:
        return read_text_file(data, kind=kind, name=name)

    if kind is FileKind.WORD:
        return read_word_file(data, name=name)

    return read_pdf_file(data, name=name, on_page=on_page)
