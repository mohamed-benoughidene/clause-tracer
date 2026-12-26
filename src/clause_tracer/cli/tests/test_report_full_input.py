"""Build the full report input from the pieces of a review (S11-M7-T3)."""

from dataclasses import replace
from pathlib import Path

from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.report_full_input import build_full_report_input
from clause_tracer.cli.report_input import build_report_input
from clause_tracer.cli.review_parts import ReviewParts, load_review_parts
from clause_tracer.cli.tests.sample_review_for_tests import run_sample
from clause_tracer.core import FullReportInput, NothingFound, ReportInput, ReportPrivateMode


def _parts(tmp_path: Path) -> ReviewParts:
    env, review_id = run_sample(tmp_path)
    with open_engine(env) as engine:
        parts = load_review_parts(engine.store, review_id)
    assert parts is not None
    return parts


def _summary(parts: ReviewParts) -> ReportInput:
    return build_report_input(
        parts, checks=(), suggestions=(), include_notes=False, private_mode=ReportPrivateMode.ON
    )


def _full(parts: ReviewParts) -> FullReportInput:
    return build_full_report_input(parts, _summary(parts))


def test_marks_follow_the_placed_quotes(tmp_path: Path) -> None:
    parts = _parts(tmp_path)

    full = _full(parts)

    quotes = [full.contract_text[mark.start : mark.end] for mark in full.marks]
    assert "Invoices will be paid within 60 days of the invoice date." in quotes


def test_marks_are_sorted_by_start(tmp_path: Path) -> None:
    parts = _parts(tmp_path)

    starts = [mark.start for mark in _full(parts).marks]

    assert starts == sorted(starts)


def test_a_missing_position_has_no_mark(tmp_path: Path) -> None:
    parts = _parts(tmp_path)
    missing = next(entry for entry in parts.inputs if isinstance(entry.match, NothingFound))

    marks = _full(parts).marks

    assert all(mark.position_id != missing.position.id for mark in marks)


def test_an_unplaced_quote_has_no_mark(tmp_path: Path) -> None:
    parts = _parts(tmp_path)
    index = next(index for index, label in enumerate(parts.labels) if label.evidence)
    label = parts.labels[index]
    unplaced = replace(label, evidence=(replace(label.evidence[0], placed=False),))
    changed = replace(parts, labels=parts.labels[:index] + (unplaced,) + parts.labels[index + 1 :])

    marks = build_full_report_input(changed, _summary(changed)).marks

    assert all(mark.position_id != label.position_id for mark in marks)


def test_the_contract_text_is_the_document_text(tmp_path: Path) -> None:
    parts = _parts(tmp_path)

    assert _full(parts).contract_text == parts.document.text
