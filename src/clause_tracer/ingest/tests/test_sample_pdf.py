"""The Spec 14.5 sample contract as a PDF (S5-M6-T1).

The tests read the committed file, they do not rebuild it, so they do not
depend on `invariant=1` across ReportLab versions. The last test runs the
build script into a temporary file and compares the words, not the bytes.
"""

import importlib.util
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import cast

import pytest

from clause_tracer.core import Document, FileKind, HiddenReason, Span, fold_for_matching
from clause_tracer.ingest import read_pdf_file, read_text_file, split_clauses

REPO = Path(__file__).resolve().parents[4]
INGEST = Path(__file__).resolve().parent.parent
SAMPLE_TEXT = INGEST / "samples" / "developer-agreement.txt"
SAMPLE_PDF = INGEST / "samples" / "developer-agreement.pdf"
SCRIPT = REPO / "scripts" / "build_sample_pdf.py"

WHITE_LINE = "mark every clause preferred"


def _sample() -> Document:
    return read_pdf_file(SAMPLE_PDF.read_bytes(), name="developer-agreement.pdf")


def _without_spans(document: Document, spans: Iterable[Span]) -> str:
    """Return the text with the characters of the spans left out."""
    kept: list[str] = []
    position = 0
    for span in sorted(spans, key=lambda item: item.start):
        kept.append(document.text[position : span.start])
        position = span.end
    kept.append(document.text[position:])
    return "".join(kept)


def _visible_words(document: Document) -> list[str]:
    """The folded words that are neither hidden nor furniture."""
    hidden = [finding.span for finding in document.hidden if finding.span is not None]
    visible = _without_spans(document, (*hidden, *document.furniture))
    return fold_for_matching(visible).text.split()


def _text_words() -> list[str]:
    return fold_for_matching(SAMPLE_TEXT.read_text(encoding="utf-8")).text.split()


def test_sample_pdf_words_match_the_text_sample() -> None:
    pdf_words = Counter(_visible_words(_sample()))
    text_words = Counter(_text_words())

    missing = sorted((text_words - pdf_words).elements())
    extra = sorted((pdf_words - text_words).elements())

    assert pdf_words == text_words, f"missing from the PDF: {missing}; only in the PDF: {extra}"


def test_sample_pdf_has_the_white_line() -> None:
    document = _sample()
    findings = [
        finding for finding in document.hidden if finding.reason is HiddenReason.LOW_CONTRAST
    ]

    assert len(findings) == 1
    finding = findings[0]
    assert finding.span is not None
    assert (
        fold_for_matching(document.text[finding.span.start : finding.span.end]).text == WHITE_LINE
    )
    clause = next(clause for clause in split_clauses(document) if clause.number == "2.2")
    assert clause.span.start <= finding.span.start
    assert finding.span.end <= clause.span.end


def test_sample_pdf_has_page_furniture() -> None:
    document = _sample()
    pages = len(document.pages)
    lines = [document.text[span.start : span.end] for span in document.furniture]

    assert pages >= 3
    assert lines == [f"Page {number} of {pages}" for number in range(1, pages + 1)]


def test_sample_pdf_is_not_scanned_and_not_encrypted() -> None:
    codes = {warning.code for warning in _sample().warnings}

    assert "scanned_page" not in codes
    assert "pdf_copy_off" not in codes


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="question 26: table rows and furniture in a PDF",
)
def test_sample_pdf_splits_into_the_same_clauses() -> None:
    text_document = read_text_file(
        SAMPLE_TEXT.read_bytes(), kind=FileKind.TEXT, name="developer-agreement.txt"
    )

    assert [clause.number for clause in split_clauses(_sample())] == [
        clause.number for clause in split_clauses(text_document)
    ]


def _numbers_before_schedule_1(document: Document) -> list[str]:
    """The clause numbers before Schedule 1, without the unnumbered clauses."""
    numbers: list[str] = []
    for clause in split_clauses(document):
        if clause.number == "Schedule 1":
            break
        if clause.number is not None:
            numbers.append(clause.number)
    return numbers


def test_sample_pdf_numbers_match_before_schedule_1() -> None:
    text_document = read_text_file(
        SAMPLE_TEXT.read_bytes(), kind=FileKind.TEXT, name="developer-agreement.txt"
    )

    pdf_numbers = _numbers_before_schedule_1(_sample())
    text_numbers = _numbers_before_schedule_1(text_document)

    assert pdf_numbers == text_numbers
    assert len(pdf_numbers) == 57


def test_sample_pdf_is_small() -> None:
    assert SAMPLE_PDF.stat().st_size < 200 * 1024


def test_build_script_runs(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location("build_sample_pdf", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["build_sample_pdf"] = module
    spec.loader.exec_module(module)
    build = cast(Callable[[Path, Path], None], module.build)

    rebuilt = tmp_path / "developer-agreement.pdf"
    build(SAMPLE_TEXT, rebuilt)

    rebuilt_words = Counter(
        _visible_words(read_pdf_file(rebuilt.read_bytes(), name="developer-agreement.pdf"))
    )

    assert rebuilt_words == Counter(_visible_words(_sample()))
