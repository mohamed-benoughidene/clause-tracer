"""The text sent to the AI for a scan layer, render mode 7 and a glyphless font (S8-M3-T4).

These are integration tests: they read a built PDF with `ingest` and then
run the `checking` sent-text layer on it. They live in the top-level
`tests/` folder because pipeline modules never import each other.
"""

from clause_tracer.checking import QuoteFound, check_quote
from clause_tracer.checking.sent_text import build_sent_text
from clause_tracer.core import Document, HiddenReason, Span
from clause_tracer.ingest import read_file
from clause_tracer.ingest.tests.builders.pdf import (
    PageSpec,
    Text,
    build_pdf,
    identity_h_page,
    mixed_ocr_scan_pages,
)
from clause_tracer.privacy import anonymise


def _sent_text(data: bytes, name: str) -> tuple[str, str, Document]:
    """Read one PDF and return the sent text, the placeholder text and the document."""

    document = read_file(data, name=name)
    placeholder = anonymise(document, ())
    sent = build_sent_text(placeholder, document.hidden, document.furniture)
    return sent.text, placeholder.text, document


def test_scanned_pdf_text_layer_is_sent_as_is() -> None:
    document = read_file(mixed_ocr_scan_pages().data, name="scan.pdf")
    invisible = [
        finding
        for finding in document.hidden
        if finding.reason is HiddenReason.INVISIBLE_TEXT and finding.span is not None
    ]
    assert invisible
    placeholder = anonymise(document, ())
    sent = build_sent_text(placeholder, document.hidden, document.furniture)
    assert "OCR line 2" in sent.text
    result = check_quote(sent.text, Span(start=0, end=len(sent.text)), "OCR line 2")
    assert isinstance(result, QuoteFound)


def test_render_mode_7_text_is_sent_as_is() -> None:
    built = build_pdf(
        [PageSpec(items=(Text(x=72.0, baseline=720.0, text="Render mode seven.", render_mode=7),))]
    )
    sent, placeholder, document = _sent_text(built.data, "seven.pdf")
    assert len(document.hidden) == 1
    finding = document.hidden[0]
    assert finding.reason is HiddenReason.LOW_CONTRAST
    assert finding.span is not None
    assert "Render mode seven." in sent
    assert sent == placeholder


def test_glyphless_font_text_is_sent_as_is() -> None:
    sent, placeholder, document = _sent_text(identity_h_page().data, "glyphless.pdf")
    assert document.hidden == ()
    assert sent
    assert sent == placeholder
