"""The written-by mark of a report (S11-M5-T7)."""

from datetime import UTC, datetime
from io import BytesIO

import pdfplumber
import pikepdf

from clause_tracer.core import (
    Level,
    PositionId,
    ReportInput,
    ReportItem,
    ReportPrivateMode,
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
        "item": "I {topic} {clause} {label}",
        "pencilled": "pencilled",
        "unchecked_notice": "U {count}",
        "unchecked_mark": "unchecked",
        "changed": "changed {label}",
        "decision.looks_right": "looks right",
        "ai_line": "AI wrote some of this.",
    }


def _pencilled_pdf() -> bytes:
    report = ReportInput(
        review_name="Acme review",
        playbook_name="Starter",
        playbook_as_of=datetime(2026, 12, 18, tzinfo=UTC),
        private_mode=ReportPrivateMode.ON,
        include_notes=False,
        items=(
            ReportItem(
                position_id=PositionId("pos-1"),
                topic="Payment",
                clause_number="4.2",
                level=Level.ACCEPTABLE,
                pencilled=True,
                why_by_ai=False,
                quote="Payment is due in 30 days.",
                why="The limit is 30 days.",
                decision=None,
                your_label=None,
                note=Wording(text="check it", written_by=WrittenBy.USER),
            ),
        ),
        missing=(),
        not_covered=(),
        suggestions=(),
    )
    return render_pdf(build_report(report, _templates()), author=AUTHOR).pdf


def _metadata(pdf: bytes) -> dict[str, object]:
    with pikepdf.open(BytesIO(pdf)) as document, document.open_metadata() as metadata:
        return dict(metadata)


def _page_texts(pdf: bytes) -> list[str]:
    with pdfplumber.open(BytesIO(pdf)) as opened:
        return [page.extract_text() or "" for page in opened.pages]


def test_a_report_with_ai_text_carries_the_mark() -> None:
    marked = add_written_by_mark(_pencilled_pdf(), has_ai_text=True)

    assert _metadata(marked)[f"{{{IPTC_NAMESPACE}}}DigitalSourceType"] == COMPOSITE_SYNTHETIC


def test_a_report_with_no_ai_text_is_unchanged() -> None:
    pdf = _pencilled_pdf()

    assert add_written_by_mark(pdf, has_ai_text=False) == pdf


def test_the_title_and_author_survive_the_mark() -> None:
    marked = add_written_by_mark(_pencilled_pdf(), has_ai_text=True)

    with pikepdf.open(BytesIO(marked)) as document:
        assert str(document.docinfo["/Title"]) == "T Acme review"
        assert str(document.docinfo["/Author"]) == AUTHOR
        with document.open_metadata() as metadata:
            assert metadata["dc:title"] == "T Acme review"
            assert metadata["dc:creator"] == [AUTHOR]


def test_the_mark_is_the_only_added_property() -> None:
    marked = add_written_by_mark(_pencilled_pdf(), has_ai_text=True)

    assert set(_metadata(marked)) == {
        "{http://purl.org/dc/elements/1.1/}title",
        "{http://purl.org/dc/elements/1.1/}creator",
        f"{{{IPTC_NAMESPACE}}}DigitalSourceType",
    }


def test_a_second_mark_changes_nothing() -> None:
    once = add_written_by_mark(_pencilled_pdf(), has_ai_text=True)
    twice = add_written_by_mark(once, has_ai_text=True)

    assert _metadata(twice) == _metadata(once)


def test_the_pages_are_unchanged() -> None:
    pdf = _pencilled_pdf()

    assert _page_texts(add_written_by_mark(pdf, has_ai_text=True)) == _page_texts(pdf)
