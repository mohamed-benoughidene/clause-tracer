"""The pdfplumber cross-check of the PDF reader (S5-M4-T10, ADR 0007)."""

import io
from typing import Final

import pdfplumber
import pytest

from clause_tracer.core import fold_for_matching
from clause_tracer.ingest.pdf import read_pdf_file
from clause_tracer.ingest.tests.builders.pdf import (
    PageSpec,
    Text,
    build_pdf,
    header_footer_pages,
    plain_page,
    two_column_page,
)

FIXTURES: Final[dict[str, bytes]] = {
    "plain": plain_page(["Hello world.", "Second line."]).data,
    "header_footer": header_footer_pages(3).data,
    "two_column": two_column_page().data,
    # The ligature is drawn as two letters: pdfplumber reads one glyph as one
    # character, the reader reads two letters.
    "ligature": build_pdf([PageSpec(items=(Text(x=72.0, baseline=720.0, text="fi"),))]).data,
}

KNOWN_ORDER_DIFFERENCES: Final[dict[str, str]] = {
    # The fixture is drawn one column after the other; pdfplumber reads it
    # row by row. The words agree, the order does not.
    "two_column": "column first in the stream, row by row in pdfplumber",
}


def _words(text: str) -> list[str]:
    return fold_for_matching(text).text.split()


def _pdfplumber_words(data: bytes) -> list[str]:
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        parts = [page.extract_text() or "" for page in pdf.pages]
    return _words("\n".join(parts))


@pytest.mark.parametrize("name", sorted(FIXTURES))
def test_words_agree_with_pdfplumber(name: str) -> None:
    data = FIXTURES[name]

    ours = _words(read_pdf_file(data, name="a.pdf").text)
    theirs = _pdfplumber_words(data)

    differing = sorted(set(ours) ^ set(theirs))
    assert sorted(ours) == sorted(theirs), f"words that differ: {differing}"
    if name in KNOWN_ORDER_DIFFERENCES:
        assert ours != theirs, KNOWN_ORDER_DIFFERENCES[name]
