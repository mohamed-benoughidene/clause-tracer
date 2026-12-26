"""The full-contract report, built by code from the templates (S11-M7-T2)."""

from datetime import UTC, datetime

import pytest

from clause_tracer.core import (
    CheckDecision,
    FullReportInput,
    Level,
    PositionId,
    ReportInput,
    ReportItem,
    ReportMark,
    ReportMissing,
    ReportPrivateMode,
    ReportSuggestion,
    SuggestionState,
    Wording,
    WrittenBy,
)
from clause_tracer.outputs.report_full import build_full_report
from clause_tracer.outputs.report_layout import (
    Block,
    BlockKind,
    ReportDocument,
    Run,
    report_text,
)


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
        "item.no_clause": "IN {topic} {label}",
        "pencilled": "pencilled",
        "unchecked_notice": "U {count}",
        "unchecked_mark": "unchecked",
        "changed": "changed {label}",
        "decision.looks_right": "looks right",
        "decision.ask_about_it": "ask about it",
        "decision.does_not_matter": "does not matter",
        "note": "N {text}",
        "ai_line": "AI line",
        "heading.missing": "HM {count}",
        "heading.not_covered": "HNC {count}",
        "heading.suggestions": "HS",
        "missing_line": "ML {topic} {text}",
        "not_covered_line": "NCL {type} {count}",
        "suggestion_line": "SL {clause} {text}",
        "suggestion_line.no_clause": "SLN {text}",
        "suggestion_unsure": "SU",
        "suggestion_not_rechecked": "SNR",
        "heading.contract": "Contract",
        "heading.key": "Key",
        "mark": "[{count}]",
        "key_line": "[{count}] {topic} · {label}",
        "key_line.not_marked": "[{count}] {topic} · {label} · no quote marked",
    }


def _item(**changes: object) -> ReportItem:
    fields: dict[str, object] = {
        "position_id": PositionId("pos-1"),
        "topic": "Payment",
        "clause_number": "4.2",
        "level": Level.ACCEPTABLE,
        "pencilled": False,
        "why_by_ai": False,
        "quote": "Payment is due in 30 days.",
        "why": "The limit is 30 days.",
        "decision": CheckDecision.LOOKS_RIGHT,
        "your_label": None,
        "note": None,
    }
    fields.update(changes)
    return ReportItem(**fields)  # type: ignore[arg-type]


def _report(**changes: object) -> ReportInput:
    fields: dict[str, object] = {
        "review_name": "Acme review",
        "playbook_name": "Starter",
        "playbook_as_of": datetime(2026, 12, 18, 10, 5, tzinfo=UTC),
        "private_mode": ReportPrivateMode.ON,
        "include_notes": False,
        "items": (),
        "missing": (),
        "not_covered": (),
        "suggestions": (),
    }
    fields.update(changes)
    return ReportInput(**fields)  # type: ignore[arg-type]


def _full(
    contract_text: str,
    marks: tuple[ReportMark, ...] = (),
    items: tuple[ReportItem, ...] = (),
    **changes: object,
) -> FullReportInput:
    return FullReportInput(
        summary=_report(items=items, **changes),
        contract_text=contract_text,
        marks=marks,
    )


def _contracts(document: ReportDocument) -> list[Block]:
    return [block for block in document.blocks if block.kind is BlockKind.CONTRACT]


def _line_texts(document: ReportDocument) -> list[str]:
    return [block.text for block in document.blocks if block.kind is BlockKind.LINE]


def test_the_text_is_kept_line_by_line() -> None:
    document = build_full_report(_full("First line.\n\nThird line."), _templates())

    lines = _contracts(document)

    assert len(lines) == 2
    assert ["".join(run.text for run in block.runs if not run.is_marker) for block in lines] == [
        "First line.",
        "Third line.",
    ]


def test_a_mark_is_highlighted_and_numbered() -> None:
    item = _item(level=Level.ACCEPTABLE)
    mark = ReportMark(position_id=PositionId("pos-1"), start=11, end=18)

    document = build_full_report(_full("Pay within 60 days.", (mark,), (item,)), _templates())

    assert _contracts(document)[0].runs == (
        Run(text="Pay within ", level=None, is_marker=False),
        Run(text="60 days", level=Level.ACCEPTABLE, is_marker=False),
        Run(text="[1]", level=None, is_marker=True),
        Run(text=".", level=None, is_marker=False),
    )


def test_overlapping_marks_take_the_worst_level() -> None:
    walk_away = _item(position_id=PositionId("pos-1"), topic="Indemnity", level=Level.WALK_AWAY)
    acceptable = _item(position_id=PositionId("pos-2"), topic="Payment", level=Level.ACCEPTABLE)
    marks = (
        ReportMark(position_id=PositionId("pos-1"), start=0, end=10),
        ReportMark(position_id=PositionId("pos-2"), start=5, end=15),
    )

    document = build_full_report(
        _full("0123456789abcde", marks, (walk_away, acceptable)), _templates()
    )

    assert _contracts(document)[0].runs == (
        Run(text="01234", level=Level.WALK_AWAY, is_marker=False),
        Run(text="56789", level=Level.WALK_AWAY, is_marker=False),
        Run(text="[1]", level=None, is_marker=True),
        Run(text="abcde", level=Level.ACCEPTABLE, is_marker=False),
        Run(text="[2]", level=None, is_marker=True),
    )


def test_two_marks_ending_together_give_two_markers_in_order() -> None:
    first = _item(position_id=PositionId("pos-1"))
    second = _item(position_id=PositionId("pos-2"))
    marks = (
        ReportMark(position_id=PositionId("pos-2"), start=0, end=5),
        ReportMark(position_id=PositionId("pos-1"), start=0, end=5),
    )

    document = build_full_report(_full("abcde", marks, (first, second)), _templates())

    runs = _contracts(document)[0].runs

    assert [run.text for run in runs] == ["abcde", "[1]", "[2]"]
    assert all(run.is_marker for run in runs[1:])


def test_a_mark_across_two_lines_is_cut_at_the_line_end() -> None:
    item = _item(level=Level.UNSURE)
    mark = ReportMark(position_id=PositionId("pos-1"), start=5, end=15)

    document = build_full_report(_full("abcdefghij\nklmnopqrst", (mark,), (item,)), _templates())

    first, second = _contracts(document)

    assert [run.text for run in first.runs] == ["abcde", "fghij"]
    assert [run.text for run in second.runs] == ["klmn", "[1]", "opqrst"]


def test_the_key_has_a_line_for_each_item() -> None:
    pencilled = _item(
        position_id=PositionId("pos-1"),
        topic="Payment",
        level=Level.ACCEPTABLE,
        pencilled=True,
    )
    not_marked = _item(position_id=PositionId("pos-2"), topic="Term", level=Level.PREFERRED)
    mark = ReportMark(position_id=PositionId("pos-1"), start=11, end=18)

    document = build_full_report(
        _full("Pay within 60 days.", (mark,), (pencilled, not_marked)), _templates()
    )

    assert _line_texts(document) == [
        "[1] Payment · acceptable (pencilled)",
        "[2] Term · preferred · no quote marked",
    ]


def test_the_item_blocks_are_not_repeated() -> None:
    item = _item()
    mark = ReportMark(position_id=PositionId("pos-1"), start=11, end=18)

    document = build_full_report(_full("Pay within 60 days.", (mark,), (item,)), _templates())

    kinds = {block.kind for block in document.blocks}

    assert BlockKind.ITEM not in kinds
    assert BlockKind.QUOTE not in kinds
    assert BlockKind.WHY not in kinds


def test_the_missing_and_suggestions_lists_follow_the_key() -> None:
    item = _item()
    mark = ReportMark(position_id=PositionId("pos-1"), start=11, end=18)
    missing = ReportMissing(
        topic="Insurance", why="The contract is silent.", level=Level.WALK_AWAY, decision=None
    )
    suggestion = ReportSuggestion(
        clause_number="4.2",
        after=Wording(text="Pay within 30 days.", written_by=WrittenBy.CODE),
        state=SuggestionState.CHECKED,
    )

    document = build_full_report(
        _full(
            "Pay within 60 days.",
            (mark,),
            (item,),
            missing=(missing,),
            suggestions=(suggestion,),
        ),
        _templates(),
    )

    texts = [block.text for block in document.blocks]
    key_at = texts.index("[1] Payment · acceptable")
    missing_at = texts.index("HM 1")
    suggestions_at = texts.index("HS")

    assert key_at < missing_at < suggestions_at
    assert texts[missing_at + 1] == "ML Insurance The contract is silent."
    assert texts[suggestions_at + 1] == "SL 4.2 Pay within 30 days."


def test_a_mark_on_an_unknown_position_raises() -> None:
    mark = ReportMark(position_id=PositionId("pos-9"), start=0, end=1)

    with pytest.raises(ValueError, match="a mark names a position that has no item"):
        build_full_report(_full("abc", (mark,), (_item(),)), _templates())


def test_a_mark_past_the_end_raises() -> None:
    mark = ReportMark(position_id=PositionId("pos-1"), start=0, end=4)

    with pytest.raises(ValueError, match="a mark ends after the contract text"):
        build_full_report(_full("abc", (mark,), (_item(),)), _templates())


def test_a_missing_template_raises() -> None:
    templates = _templates()
    del templates["heading.contract"]

    with pytest.raises(ValueError, match="missing entry: heading.contract"):
        build_full_report(_full("abc"), templates)


def test_report_text_of_a_full_report_ends_with_the_footer() -> None:
    document = build_full_report(_full("Pay within 60 days."), _templates())

    assert report_text(document).endswith(document.footer + "\n")
