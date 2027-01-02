"""The report layout, built by code from the templates (S11-M5-T5)."""

import tomllib
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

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
    ReportNotCovered,
    ReportPrivateMode,
    ReportSuggestion,
    SuggestionState,
    Wording,
    WrittenBy,
)
from clause_tracer.outputs.report_full import build_full_report
from clause_tracer.outputs.report_layout import (
    REPORT_TEMPLATES_PATH,
    Block,
    BlockKind,
    ReportDocument,
    build_report,
    cut_quote,
    load_report_templates,
    report_text,
)


def _templates() -> dict[str, str]:
    return {
        "title": "T {review}",
        "playbook": "P {playbook} {when} {mode}",
        "mode.on": "on",
        "mode.off": "off",
        "mode.mixed": "mixed",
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
        "suggestion_line.new_clause": "SLNC {topic}: {text}",
        "suggestion_unsure": "SU",
        "suggestion_not_rechecked": "SNR",
    }


def _write_templates(path: Path, entries: Mapping[str, str | None]) -> Path:
    lines: list[str] = []
    for key, text in entries.items():
        lines.append(f'[entry."{key}"]')
        if text is not None:
            lines.append(f'text = "{text}"')
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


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


def _kinds(blocks: tuple[Block, ...]) -> list[BlockKind]:
    return [block.kind for block in blocks]


def _text_of(document: ReportDocument, kind: BlockKind) -> str:
    return next(block.text for block in document.blocks if block.kind is kind)


@pytest.mark.parametrize(
    ("mode", "word"),
    [
        (ReportPrivateMode.ON, "on"),
        (ReportPrivateMode.OFF, "off"),
        (ReportPrivateMode.MIXED, "mixed"),
    ],
)
def test_the_mode_line_shows_on_off_or_mixed(mode: ReportPrivateMode, word: str) -> None:
    document = build_report(_report(private_mode=mode), _templates())

    assert f"P Starter 2026-12-18 10:05 UTC {word}" in report_text(document)


def test_the_shipped_mixed_words_are_exact() -> None:
    templates = load_report_templates(REPORT_TEMPLATES_PATH)

    assert templates["mode.mixed"] == "On for some steps, off for others"


def test_the_loader_refuses_a_missing_entry(tmp_path: Path) -> None:
    entries = _templates()
    del entries["title"]
    path = _write_templates(tmp_path / "report.toml", entries)

    with pytest.raises(ValueError, match="missing entry: title"):
        load_report_templates(path)


def test_the_loader_refuses_a_missing_mixed_mode_entry(tmp_path: Path) -> None:
    entries = _templates()
    del entries["mode.mixed"]
    path = _write_templates(tmp_path / "report.toml", entries)

    with pytest.raises(ValueError, match="missing entry: mode.mixed"):
        load_report_templates(path)


def test_the_loader_refuses_an_unknown_slot(tmp_path: Path) -> None:
    entries = _templates()
    entries["title"] = "T {nope}"
    path = _write_templates(tmp_path / "report.toml", entries)

    with pytest.raises(ValueError, match="entry title uses an unknown slot: nope"):
        load_report_templates(path)


def test_the_loader_refuses_an_entry_with_no_text(tmp_path: Path) -> None:
    entries: dict[str, str | None] = dict(_templates())
    entries["title"] = None
    path = _write_templates(tmp_path / "report.toml", entries)

    with pytest.raises(ValueError, match="entry title has no text"):
        load_report_templates(path)


def test_cut_quote_keeps_a_short_quote() -> None:
    assert cut_quote("Payment is due in 30 days.") == "Payment is due in 30 days."


def test_cut_quote_cuts_at_a_space() -> None:
    text = " ".join(["word"] * 300)

    cut = cut_quote(text)

    assert len(cut) <= 161
    assert cut.endswith("…")
    assert cut[:-1].split() == text.split()[: len(cut[:-1].split())]


def test_cut_quote_joins_lines() -> None:
    assert cut_quote("a\n  b") == "a b"


def test_the_counts_include_missing_positions() -> None:
    report = _report(
        missing=(
            ReportMissing(topic="Limit", why="No limit.", level=Level.WALK_AWAY, decision=None),
        )
    )

    document = build_report(report, _templates())

    assert "C walk_away 1" in _text_of(document, BlockKind.COUNTS)


def test_the_unchecked_notice_counts_missing_positions() -> None:
    report = _report(
        missing=(
            ReportMissing(topic="Limit", why="No limit.", level=Level.WALK_AWAY, decision=None),
        )
    )

    document = build_report(report, _templates())

    assert _text_of(document, BlockKind.NOTICE) == "U 1"


def test_the_counts_follow_the_shown_label() -> None:
    report = _report(
        items=(
            _item(
                level=Level.WALK_AWAY,
                decision=CheckDecision.CHANGED,
                your_label=Level.UNSURE,
            ),
        )
    )

    document = build_report(report, _templates())
    counts = _text_of(document, BlockKind.COUNTS)

    assert "C unsure 1" in counts
    assert "C walk_away 0" in counts


def test_the_blocks_are_in_the_order_of_the_spec() -> None:
    report = _report(
        items=(_item(decision=CheckDecision.LOOKS_RIGHT),),
        missing=(
            ReportMissing(
                topic="Limit",
                why="No limit.",
                level=Level.WALK_AWAY,
                decision=CheckDecision.LOOKS_RIGHT,
            ),
        ),
        not_covered=(ReportNotCovered(clause_type="Payment", count=2),),
        suggestions=(
            ReportSuggestion(
                clause_number="4.2",
                after=Wording(text="Pay in 30 days.", written_by=WrittenBy.USER),
                state=SuggestionState.CHECKED,
            ),
        ),
    )

    document = build_report(report, _templates())

    assert _kinds(document.blocks) == [
        BlockKind.TITLE,
        BlockKind.META,
        BlockKind.COUNTS,
        BlockKind.ITEM,
        BlockKind.QUOTE,
        BlockKind.WHY,
        BlockKind.CHANGE,
        BlockKind.HEADING,
        BlockKind.LINE,
        BlockKind.HEADING,
        BlockKind.LINE,
        BlockKind.HEADING,
        BlockKind.LINE,
    ]


def test_an_empty_report_has_title_meta_and_counts_only() -> None:
    document = build_report(_report(), _templates())

    assert _kinds(document.blocks) == [BlockKind.TITLE, BlockKind.META, BlockKind.COUNTS]


def test_the_ai_line_shows_only_with_ai_text() -> None:
    pencilled = build_report(_report(items=(_item(pencilled=True),)), _templates())
    reasoned = build_report(_report(items=(_item(why_by_ai=True),)), _templates())
    ai_suggestion = build_report(
        _report(
            suggestions=(
                ReportSuggestion(
                    clause_number="4.2",
                    after=Wording(text="Pay in 30 days.", written_by=WrittenBy.AI),
                    state=SuggestionState.CHECKED,
                ),
            )
        ),
        _templates(),
    )
    user_suggestion = build_report(
        _report(
            items=(_item(pencilled=False, why_by_ai=False),),
            suggestions=(
                ReportSuggestion(
                    clause_number="4.2",
                    after=Wording(text="Pay in 30 days.", written_by=WrittenBy.USER),
                    state=SuggestionState.CHECKED,
                ),
            ),
        ),
        _templates(),
    )

    assert BlockKind.AI_LINE in _kinds(pencilled.blocks)
    assert BlockKind.AI_LINE in _kinds(reasoned.blocks)
    assert BlockKind.AI_LINE in _kinds(ai_suggestion.blocks)
    assert BlockKind.AI_LINE not in _kinds(user_suggestion.blocks)
    assert user_suggestion.has_ai_text is False


def test_the_unchecked_notice_counts_items_with_no_decision() -> None:
    document = build_report(_report(items=(_item(decision=None),)), _templates())

    assert _text_of(document, BlockKind.NOTICE) == "U 1"


def test_an_unchecked_item_is_marked() -> None:
    document = build_report(_report(items=(_item(decision=None),)), _templates())

    assert _text_of(document, BlockKind.ITEM).endswith(" · unchecked")


def test_a_note_is_left_out_unless_asked() -> None:
    note = Wording(text="check it", written_by=WrittenBy.USER)
    without = build_report(_report(items=(_item(note=note),)), _templates())
    with_notes = build_report(_report(items=(_item(note=note),), include_notes=True), _templates())

    assert BlockKind.NOTE not in _kinds(without.blocks)
    notes = [block.text for block in with_notes.blocks if block.kind is BlockKind.NOTE]
    assert notes == ["N check it"]


def test_a_quote_is_wrapped_in_marks() -> None:
    document = build_report(_report(items=(_item(),)), _templates())

    quote = _text_of(document, BlockKind.QUOTE)

    assert quote.startswith("“")
    assert quote.endswith("”")


def test_an_unsure_suggestion_is_marked() -> None:
    report = _report(
        suggestions=(
            ReportSuggestion(
                clause_number="4.2",
                after=Wording(text="Pay in 30 days.", written_by=WrittenBy.USER),
                state=SuggestionState.UNSURE,
            ),
        )
    )

    document = build_report(report, _templates())

    assert _text_of(document, BlockKind.LINE).endswith(" · SU")


def test_a_suggestion_not_rechecked_is_marked() -> None:
    report = _report(
        suggestions=(
            ReportSuggestion(
                clause_number="4.2",
                after=Wording(text="Pay in 30 days.", written_by=WrittenBy.USER),
                state=SuggestionState.NOT_RECHECKED,
            ),
        )
    )

    document = build_report(report, _templates())

    assert _text_of(document, BlockKind.LINE).endswith(" · SNR")


def test_the_time_is_written_in_utc() -> None:
    report = _report(
        playbook_as_of=datetime(2026, 12, 18, 11, 5, tzinfo=timezone(timedelta(hours=1)))
    )

    document = build_report(report, _templates())

    assert "2026-12-18 10:05 UTC" in _text_of(document, BlockKind.META)


def test_report_text_ends_with_the_footer() -> None:
    document = build_report(_report(items=(_item(),)), _templates())

    text = report_text(document)
    paragraphs = text.rstrip("\n").split("\n\n")

    assert paragraphs[-1] == document.footer
    assert text.endswith(document.footer + "\n")


def test_the_report_is_the_same_twice() -> None:
    templates = _templates()
    report = _report(items=(_item(),))

    assert build_report(report, templates) == build_report(report, templates)


HERE = Path(__file__).resolve().parent
CASES_PATH = HERE / "tables" / "report_cases.toml"
TEMPLATE_PATH = HERE.parent / "templates" / "report.toml"


def _note(row: Mapping[str, Any]) -> Wording | None:
    if "note_text" not in row:
        return None
    return Wording(text=row["note_text"], written_by=WrittenBy(row["note_by"]))


def _case_item(row: Mapping[str, Any]) -> ReportItem:
    return ReportItem(
        position_id=PositionId(row["position_id"]),
        topic=row["topic"],
        clause_number=row.get("clause_number"),
        level=Level(row["level"]),
        pencilled=row["pencilled"],
        why_by_ai=row["why_by_ai"],
        quote=row.get("quote"),
        why=row["why"],
        decision=CheckDecision(row["decision"]) if "decision" in row else None,
        your_label=Level(row["your_label"]) if "your_label" in row else None,
        note=_note(row),
    )


def _case_input(row: Mapping[str, Any]) -> ReportInput:
    return ReportInput(
        review_name=row["review_name"],
        playbook_name=row["playbook_name"],
        playbook_as_of=row["playbook_as_of"],
        private_mode=ReportPrivateMode.ON if row["private_mode"] else ReportPrivateMode.OFF,
        include_notes=row["include_notes"],
        items=tuple(_case_item(item) for item in row.get("items", [])),
        missing=tuple(
            ReportMissing(
                topic=m["topic"],
                why=m["why"],
                level=Level(m["level"]),
                decision=CheckDecision(m["decision"]) if "decision" in m else None,
            )
            for m in row.get("missing", [])
        ),
        not_covered=tuple(
            ReportNotCovered(clause_type=n["clause_type"], count=n["count"])
            for n in row.get("not_covered", [])
        ),
        suggestions=tuple(
            ReportSuggestion(
                clause_number=s.get("clause_number"),
                after=Wording(text=s["after_text"], written_by=WrittenBy(s["after_by"])),
                state=SuggestionState(s["state"]),
            )
            for s in row.get("suggestions", [])
        ),
    )


CASE_ROWS: list[Mapping[str, Any]] = tomllib.loads(CASES_PATH.read_text(encoding="utf-8"))["case"]


@pytest.mark.parametrize("row", CASE_ROWS, ids=[row["id"] for row in CASE_ROWS])
def test_report_table(row: Mapping[str, Any]) -> None:
    templates = load_report_templates(TEMPLATE_PATH)
    if row.get("format") == "full":
        full = FullReportInput(
            summary=_case_input(row),
            contract_text=row["contract_text"],
            marks=tuple(
                ReportMark(position_id=PositionId(m["position_id"]), start=m["start"], end=m["end"])
                for m in row.get("marks", [])
            ),
        )
        assert report_text(build_full_report(full, templates)) == row["expected"]
    else:
        assert report_text(build_report(_case_input(row), templates)) == row["expected"]


def test_a_condition_is_a_second_quote_after_the_quote() -> None:
    # S10B-M1-T5 (item A): the condition is drawn under the quote, in the same style.
    document = build_report(
        _report(items=(_item(condition="Only if the Client pays in full."),)), _templates()
    )

    quotes = [block.text for block in document.blocks if block.kind is BlockKind.QUOTE]

    assert quotes == ["“Payment is due in 30 days.”", "“Only if the Client pays in full.”"]


def test_an_item_without_a_condition_draws_one_quote() -> None:
    document = build_report(_report(items=(_item(),)), _templates())

    quotes = [block.text for block in document.blocks if block.kind is BlockKind.QUOTE]

    assert len(quotes) == 1
