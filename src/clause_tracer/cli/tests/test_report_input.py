"""Build the report input from the pieces of a review (S11-M6-T2)."""

from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.report_input import build_report_input, report_private_mode
from clause_tracer.cli.review_parts import ReviewParts, load_review_parts
from clause_tracer.cli.tests.sample_review_for_tests import run_sample
from clause_tracer.core import (
    CheckDecision,
    Level,
    PanelPart,
    PanelText,
    PositionCheck,
    PositionPanel,
    PositionType,
    PrivacyMode,
    ReasonCode,
    ReportPrivateMode,
    Span,
    Wording,
    WrittenBy,
)
from clause_tracer.core.ids import PositionId
from clause_tracer.core.tests.shapes_for_tests import make_suggestion
from clause_tracer.outputs import shown_level


def _parts(tmp_path: Path) -> ReviewParts:
    env, review_id = run_sample(tmp_path)
    with open_engine(env) as engine:
        parts = load_review_parts(engine.store, review_id)
    assert parts is not None
    return parts


def _check(
    parts: ReviewParts,
    position_id: PositionId,
    *,
    decision: CheckDecision | None = None,
    your_label: Level | None = None,
    note: Wording | None = None,
) -> PositionCheck:
    return PositionCheck(
        review_id=parts.row.review_id,
        position_id=position_id,
        schema_version=1,
        decision=decision,
        your_label=your_label,
        note=note,
        changed_at=parts.as_of,
    )


def test_every_position_is_an_item_or_a_gap(tmp_path: Path) -> None:
    parts = _parts(tmp_path)

    report = build_report_input(
        parts, checks=(), suggestions=(), include_notes=False, private_mode=ReportPrivateMode.ON
    )

    assert len(report.items) + len(report.missing) == len(parts.playbook.positions)


def test_a_quote_is_the_real_text(tmp_path: Path) -> None:
    parts = _parts(tmp_path)

    report = build_report_input(
        parts, checks=(), suggestions=(), include_notes=False, private_mode=ReportPrivateMode.ON
    )

    item = next(item for item in report.items if item.clause_number == "5.4")
    assert item.quote == "Invoices will be paid within 60 days of the invoice date."


def test_the_sample_counts(tmp_path: Path) -> None:
    parts = _parts(tmp_path)

    report = build_report_input(
        parts, checks=(), suggestions=(), include_notes=False, private_mode=ReportPrivateMode.ON
    )

    counts = Counter([shown_level(item) for item in report.items])
    counts.update(gap.level for gap in report.missing)
    assert counts == {
        Level.WALK_AWAY: 3,
        Level.UNSURE: 3,
        Level.ACCEPTABLE: 4,
        Level.PREFERRED: 1,
    }


def test_a_changed_label_is_shown(tmp_path: Path) -> None:
    parts = _parts(tmp_path)
    walk_away = next(label for label in parts.labels if label.level is Level.WALK_AWAY)
    check = _check(
        parts,
        walk_away.position_id,
        decision=CheckDecision.CHANGED,
        your_label=Level.PREFERRED,
    )

    report = build_report_input(
        parts,
        checks=(check,),
        suggestions=(),
        include_notes=False,
        private_mode=ReportPrivateMode.ON,
    )

    item = next(item for item in report.items if item.position_id == walk_away.position_id)
    assert item.your_label is Level.PREFERRED
    assert shown_level(item) is Level.PREFERRED


def test_a_note_is_left_out_unless_asked(tmp_path: Path) -> None:
    parts = _parts(tmp_path)
    position = parts.playbook.positions[0]
    check = _check(
        parts,
        position.id,
        decision=CheckDecision.LOOKS_RIGHT,
        note=Wording(text="Please keep this.", written_by=WrittenBy.USER),
    )

    without = build_report_input(
        parts,
        checks=(check,),
        suggestions=(),
        include_notes=False,
        private_mode=ReportPrivateMode.ON,
    )
    with_notes = build_report_input(
        parts,
        checks=(check,),
        suggestions=(),
        include_notes=True,
        private_mode=ReportPrivateMode.ON,
    )

    without_item = next(item for item in without.items if item.position_id == position.id)
    with_item = next(item for item in with_notes.items if item.position_id == position.id)
    assert without_item.note is None
    assert with_item.note is not None
    assert with_item.note.text == "Please keep this."


def test_the_names_are_put_back(tmp_path: Path) -> None:
    parts = _parts(tmp_path)
    clause = parts.clauses[0]
    suggestion = make_suggestion(str(parts.row.review_id), str(clause.id), parts.as_of)

    report = build_report_input(
        parts,
        checks=(),
        suggestions=(suggestion,),
        include_notes=False,
        private_mode=ReportPrivateMode.ON,
    )

    texts = [item.quote for item in report.items if item.quote is not None]
    texts += [item.why for item in report.items]
    texts += [saved.after.text for saved in report.suggestions]
    assert all("⟦" not in text for text in texts)


def test_not_covered_is_counted_by_type(tmp_path: Path) -> None:
    parts = _parts(tmp_path)

    report = build_report_input(
        parts, checks=(), suggestions=(), include_notes=False, private_mode=ReportPrivateMode.ON
    )

    counts = [(entry.count, entry.clause_type) for entry in report.not_covered]
    assert counts == sorted(counts, key=lambda pair: (-pair[0], pair[1]))
    assert sum(entry.count for entry in report.not_covered) == len(parts.types.items)


def test_a_suggestion_is_listed(tmp_path: Path) -> None:
    parts = _parts(tmp_path)
    clause = parts.clauses[0]
    suggestion = make_suggestion(str(parts.row.review_id), str(clause.id), parts.as_of)

    report = build_report_input(
        parts,
        checks=(),
        suggestions=(suggestion,),
        include_notes=False,
        private_mode=ReportPrivateMode.ON,
    )

    assert len(report.suggestions) == 1
    saved = report.suggestions[0]
    assert saved.clause_number == clause.number
    assert saved.state == suggestion.state


def test_the_playbook_time_is_the_snapshot_time(tmp_path: Path) -> None:
    parts = _parts(tmp_path)

    report = build_report_input(
        parts, checks=(), suggestions=(), include_notes=False, private_mode=ReportPrivateMode.ON
    )

    assert report.playbook_as_of == parts.as_of


def test_private_mode_is_the_one_the_caller_gives(tmp_path: Path) -> None:
    parts = _parts(tmp_path)

    report = build_report_input(
        parts,
        checks=(),
        suggestions=(),
        include_notes=False,
        private_mode=ReportPrivateMode.MIXED,
    )

    assert report.private_mode is ReportPrivateMode.MIXED


@pytest.mark.parametrize(
    ("modes", "row_mode", "expected"),
    [
        ({"extract": PrivacyMode.ON, "judge": PrivacyMode.ON}, PrivacyMode.OFF, "on"),
        ({"extract": PrivacyMode.OFF, "judge": PrivacyMode.OFF}, PrivacyMode.ON, "off"),
        ({"extract": PrivacyMode.ON, "judge": PrivacyMode.OFF}, PrivacyMode.ON, "mixed"),
        ({}, PrivacyMode.OFF, "off"),
        ({}, PrivacyMode.ON, "on"),
    ],
)
def test_report_mode_follows_the_steps_that_ran(
    modes: dict[str, PrivacyMode], row_mode: PrivacyMode, expected: str
) -> None:
    assert report_private_mode(modes, row_mode).value == expected


def test_mismatched_positions_raise(tmp_path: Path) -> None:
    parts = _parts(tmp_path)
    swapped = replace(parts, labels=(parts.labels[1], parts.labels[0], *parts.labels[2:]))

    try:
        build_report_input(
            swapped,
            checks=(),
            suggestions=(),
            include_notes=False,
            private_mode=ReportPrivateMode.ON,
        )
    except ValueError as error:
        assert str(error) == "the labels and the inputs do not name the same positions"
    else:
        raise AssertionError("no ValueError")


def _with_condition(parts: ReviewParts, *, conditional: bool) -> tuple[ReviewParts, PositionId]:
    """The first labelled quote of the review, with a condition quote right after it."""

    label = next(label for label in parts.labels if label.evidence)
    first = label.evidence[0]
    condition = Span(start=first.quote.end + 1, end=first.quote.end + 6)
    reasons = (ReasonCode.CONDITIONAL_YES,) if conditional else label.reasons
    changed = replace(
        label,
        reasons=reasons,
        evidence=(first, replace(first, quote=condition)),
    )
    labels = tuple(changed if one is label else one for one in parts.labels)
    return replace(parts, labels=labels), label.position_id


def test_a_conditional_yes_carries_its_condition(tmp_path: Path) -> None:
    parts = _parts(tmp_path)
    changed, position_id = _with_condition(parts, conditional=True)

    report = build_report_input(
        changed, checks=(), suggestions=(), include_notes=False, private_mode=ReportPrivateMode.ON
    )

    item = next(item for item in report.items if item.position_id == position_id)
    label = next(label for label in changed.labels if label.position_id == position_id)
    assert (
        item.quote
        == changed.document.text[label.evidence[0].quote.start : label.evidence[0].quote.end]
    )
    assert (
        item.condition
        == changed.document.text[label.evidence[1].quote.start : label.evidence[1].quote.end]
    )


def test_an_item_without_a_conditional_yes_has_no_condition(tmp_path: Path) -> None:
    parts = _parts(tmp_path)
    changed, position_id = _with_condition(parts, conditional=False)

    report = build_report_input(
        changed, checks=(), suggestions=(), include_notes=False, private_mode=ReportPrivateMode.ON
    )

    item = next(item for item in report.items if item.position_id == position_id)
    assert item.condition is None


def test_a_note_reaches_the_report_and_changes_no_label(tmp_path: Path) -> None:
    parts = _parts(tmp_path)
    words = next(p for p in parts.playbook.positions if p.type is PositionType.WORDS)
    note = "Clause 9.1 also has an exception. Read it: an exception can change the result."
    panels = tuple(
        PositionPanel(
            position_id=panel.position_id,
            parts=(
                *panel.parts,
                PanelText(part=PanelPart.NOTE, text=note, written_by=WrittenBy.CODE),
            ),
        )
        if panel.position_id == words.id
        else panel
        for panel in parts.panels
    )
    noted = replace(parts, panels=panels)
    before = build_report_input(
        parts,
        checks=(),
        suggestions=(),
        include_notes=False,
        private_mode=ReportPrivateMode.ON,
    )
    after = build_report_input(
        noted,
        checks=(),
        suggestions=(),
        include_notes=False,
        private_mode=ReportPrivateMode.ON,
    )
    item_before = next(item for item in before.items if item.position_id == words.id)
    item_after = next(item for item in after.items if item.position_id == words.id)
    assert note not in item_before.why
    assert note in item_after.why
    assert [shown_level(item) for item in before.items] == [
        shown_level(item) for item in after.items
    ]
