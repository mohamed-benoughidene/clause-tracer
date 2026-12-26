"""A new clause is listed under Suggestions with its topic, and counts for the AI mark."""

from datetime import UTC, datetime

from clause_tracer.core import (
    ReportInput,
    ReportPrivateMode,
    ReportSuggestion,
    SuggestionState,
    Wording,
    WrittenBy,
)
from clause_tracer.outputs import load_report_templates
from clause_tracer.outputs.report_layout import (
    REPORT_TEMPLATES_PATH,
    build_report,
    contains_ai_text,
)


def _report(suggestions: tuple[ReportSuggestion, ...]) -> ReportInput:
    return ReportInput(
        review_name="Sample",
        playbook_name="Playbook",
        playbook_as_of=datetime(2026, 12, 26, tzinfo=UTC),
        private_mode=ReportPrivateMode.OFF,
        include_notes=False,
        items=(),
        missing=(),
        not_covered=(),
        suggestions=suggestions,
    )


def _new_clause(written_by: WrittenBy) -> ReportSuggestion:
    return ReportSuggestion(
        clause_number=None,
        after=Wording(text="Payment is due within 30 days.", written_by=written_by),
        state=SuggestionState.CHECKED,
        topic="Payment terms",
    )


def test_a_new_clause_is_listed_with_its_topic() -> None:
    document = build_report(
        _report((_new_clause(WrittenBy.USER),)),
        load_report_templates(REPORT_TEMPLATES_PATH),
    )
    lines = [block.text for block in document.blocks if block.text.startswith("Payment terms")]
    assert lines == ["Payment terms: Payment is due within 30 days."]


def test_a_new_clause_the_ai_wrote_carries_the_mark() -> None:
    assert contains_ai_text(_report((_new_clause(WrittenBy.AI),)))


def test_a_new_clause_the_user_wrote_has_no_mark() -> None:
    assert not contains_ai_text(_report((_new_clause(WrittenBy.USER),)))
