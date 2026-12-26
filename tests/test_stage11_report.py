"""A report with AI wording carries the mark and the AI line (S11-M5-T7)."""

from datetime import UTC, datetime
from io import BytesIO

import pdfplumber
import pikepdf

from clause_tracer.core import (
    ReportInput,
    ReportPrivateMode,
    ReportSuggestion,
    SuggestionState,
    Wording,
    WrittenBy,
)
from clause_tracer.outputs.report_layout import build_report
from clause_tracer.outputs.report_mark import (
    COMPOSITE_SYNTHETIC,
    IPTC_NAMESPACE,
    add_written_by_mark,
)
from clause_tracer.outputs.report_pdf import render_pdf

AUTHOR = "Clause Tracer"
AI_LINE = "AI wrote some of this."


def _templates() -> dict[str, str]:
    return {
        "title": "T {review}",
        "playbook": "P {playbook} {when} {mode}",
        "mode.on": "on",
        "mode.off": "off",
        "footer": "F {mode}",
        "count": "C {label} {count}",
        "label.preferred": "preferred",
        "label.acceptable": "acceptable",
        "label.walk_away": "walk_away",
        "label.unsure": "unsure",
        "ai_line": AI_LINE,
        "heading.suggestions": "Suggestions",
        "suggestion_line": "S {clause} {text}",
    }


def _report(written_by: WrittenBy) -> ReportInput:
    return ReportInput(
        review_name="Acme review",
        playbook_name="Starter",
        playbook_as_of=datetime(2026, 12, 18, 10, 5, tzinfo=UTC),
        private_mode=ReportPrivateMode.ON,
        include_notes=False,
        items=(),
        missing=(),
        not_covered=(),
        suggestions=(
            ReportSuggestion(
                clause_number="4.2",
                after=Wording(text="Pay in 30 days.", written_by=written_by),
                state=SuggestionState.CHECKED,
            ),
        ),
    )


def _build(written_by: WrittenBy) -> tuple[bytes, bool]:
    document = build_report(_report(written_by), _templates())
    rendered = render_pdf(document, author=AUTHOR)
    return add_written_by_mark(rendered.pdf, has_ai_text=document.has_ai_text), document.has_ai_text


def _metadata(pdf: bytes) -> dict[str, object]:
    with pikepdf.open(BytesIO(pdf)) as opened, opened.open_metadata() as metadata:
        return dict(metadata)


def _page_texts(pdf: bytes) -> list[str]:
    with pdfplumber.open(BytesIO(pdf)) as opened:
        return [page.extract_text() or "" for page in opened.pages]


def test_a_report_with_ai_wording_carries_the_mark_and_the_line() -> None:
    marked, has_ai_text = _build(WrittenBy.AI)

    assert has_ai_text is True
    assert _metadata(marked)[f"{{{IPTC_NAMESPACE}}}DigitalSourceType"] == COMPOSITE_SYNTHETIC
    assert AI_LINE in _page_texts(marked)[0]


def test_a_report_with_only_code_text_has_neither() -> None:
    marked, has_ai_text = _build(WrittenBy.USER)

    assert has_ai_text is False
    assert f"{{{IPTC_NAMESPACE}}}DigitalSourceType" not in _metadata(marked)
    assert all(AI_LINE not in text for text in _page_texts(marked))
