"""The text of a report, built by code from the owner's words (Spec 4.7, ADR 0016).

Input:   a `ReportInput` and the report templates.
Output:  a `ReportDocument`: blocks of plain text, a footer and a flag for AI text.
Effects: none. The same input always gives the same document.
"""

import re
import string
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Final

from clause_tracer.core import (
    CheckDecision,
    Level,
    ReportInput,
    ReportItem,
    ReportSuggestion,
    SuggestionState,
    WrittenBy,
)

type ReportTemplates = Mapping[str, str]

QUOTE_LIMIT: Final[int] = 160
REPORT_TEMPLATES_PATH: Final[Path] = Path(__file__).resolve().parent / "templates" / "report.toml"
LEVEL_ORDER: Final[tuple[Level, ...]] = (
    Level.WALK_AWAY,
    Level.UNSURE,
    Level.ACCEPTABLE,
    Level.PREFERRED,
)
SLOT_NAMES: Final[frozenset[str]] = frozenset(
    {"review", "playbook", "when", "mode", "count", "label", "topic", "clause", "text", "type"}
)
REQUIRED_ENTRIES: Final[frozenset[str]] = frozenset(
    {
        "title",
        "playbook",
        "count",
        "mode.on",
        "mode.off",
        "mode.mixed",
        "footer",
        "ai_line",
        "unchecked_notice",
        "unchecked_mark",
        "changed",
        "decision.looks_right",
        "decision.ask_about_it",
        "decision.does_not_matter",
        "note",
        "heading.missing",
        "heading.not_covered",
        "heading.suggestions",
        "item",
        "item.no_clause",
        "missing_line",
        "not_covered_line",
        "suggestion_line",
        "suggestion_line.no_clause",
        "suggestion_line.new_clause",
        "suggestion_unsure",
        "suggestion_not_rechecked",
        "label.preferred",
        "label.acceptable",
        "label.walk_away",
        "label.unsure",
        "pencilled",
    }
)


class BlockKind(StrEnum):
    """What a block of the report is."""

    TITLE = "title"
    META = "meta"
    AI_LINE = "ai_line"
    NOTICE = "notice"
    COUNTS = "counts"
    HEADING = "heading"
    ITEM = "item"
    QUOTE = "quote"
    WHY = "why"
    CHANGE = "change"
    NOTE = "note"
    LINE = "line"
    CONTRACT = "contract"


@dataclass(frozen=True, slots=True)
class Run:
    """A piece of a contract line: plain text, a level to highlight it with, or a marker."""

    text: str
    level: Level | None
    is_marker: bool


@dataclass(frozen=True, slots=True)
class Block:
    """One block of plain text. A contract block also holds its runs."""

    kind: BlockKind
    text: str
    runs: tuple[Run, ...] = ()


@dataclass(frozen=True, slots=True)
class ReportDocument:
    """The report before it is drawn."""

    title: str
    blocks: tuple[Block, ...]
    footer: str
    has_ai_text: bool


def load_report_templates(path: Path) -> ReportTemplates:
    """Read the report templates, or raise ValueError for a broken file.

    Raises:  ValueError for an entry with no text, a slot outside the closed list,
             or a required entry that is missing.
    Effects: reads the file.
    """

    data = tomllib.loads(path.read_text(encoding="utf-8"))
    entries = data.get("entry")
    if not isinstance(entries, dict):
        raise ValueError(f"no entry table in {path.name}")
    loaded: dict[str, str] = {}
    for key, entry in entries.items():
        if not isinstance(entry, dict) or not isinstance(entry.get("text"), str):
            raise ValueError(f"entry {key} has no text")
        text: str = entry["text"]
        names = {name for _, name, _, _ in string.Formatter().parse(text) if name}
        unknown = names - SLOT_NAMES
        if unknown:
            raise ValueError(f"entry {key} uses an unknown slot: {min(unknown)}")
        loaded[key] = text
    missing = REQUIRED_ENTRIES - set(loaded)
    if missing:
        raise ValueError(f"missing entry: {min(missing)}")
    return MappingProxyType(loaded)


def cut_quote(text: str) -> str:
    """The quote on one line, cut at `QUOTE_LIMIT` characters at a space, with a closing mark."""

    one_line = re.sub(r"\s+", " ", text).strip()
    if len(one_line) <= QUOTE_LIMIT:
        return one_line
    head = one_line[:QUOTE_LIMIT]
    space = head.rfind(" ")
    if space > 0:
        head = head[:space]
    return head.rstrip(" ,;:.") + "…"


def shown_level(item: ReportItem) -> Level:
    """The label the user sees: the changed one, else the one that code picked."""

    if item.decision is CheckDecision.CHANGED and item.your_label is not None:
        return item.your_label
    return item.level


def contains_ai_text(report: ReportInput) -> bool:
    """True when AI wording is in the report: a pencilled label, reason or suggestion (ADR 0016)."""

    return any(item.pencilled or item.why_by_ai for item in report.items) or any(
        suggestion.after.written_by is WrittenBy.AI for suggestion in report.suggestions
    )


def _fill(templates: ReportTemplates, key: str, **slots: str) -> str:
    return templates[key].format(**slots)


def _suggestion_key(suggestion: ReportSuggestion) -> str:
    """The line of a suggestion: a new clause by its topic, else by its clause number."""

    if suggestion.topic is not None:
        return "suggestion_line.new_clause"
    if suggestion.clause_number is not None:
        return "suggestion_line"
    return "suggestion_line.no_clause"


def _counts(report: ReportInput, templates: ReportTemplates) -> str:
    counts = {level: 0 for level in LEVEL_ORDER}
    for item in report.items:
        counts[shown_level(item)] += 1
    for gap in report.missing:
        counts[gap.level] += 1
    parts = [
        _fill(templates, "count", label=_fill(templates, f"label.{level.value}"), count=str(n))
        for level, n in counts.items()
    ]
    return " · ".join(parts)


def _item_blocks(item: ReportItem, report: ReportInput, templates: ReportTemplates) -> list[Block]:
    level = shown_level(item)
    key = "item" if item.clause_number is not None else "item.no_clause"
    label = _fill(templates, f"label.{level.value}")
    if item.pencilled:
        label = f"{label} ({_fill(templates, 'pencilled')})"
    head = _fill(
        templates,
        key,
        topic=item.topic,
        clause=item.clause_number or "",
        label=label,
    )
    if item.decision is None:
        head = f"{head} · {_fill(templates, 'unchecked_mark')}"
    blocks = [Block(BlockKind.ITEM, head)]
    if item.quote:
        blocks.append(Block(BlockKind.QUOTE, f"“{cut_quote(item.quote)}”"))
    if item.condition:
        # S10B-M1-T5 (item A): the condition of a conditional yes, in the same quote style.
        blocks.append(Block(BlockKind.QUOTE, f"“{cut_quote(item.condition)}”"))
    if item.why:
        blocks.append(Block(BlockKind.WHY, item.why))
    if item.decision is CheckDecision.CHANGED:
        blocks.append(
            Block(
                BlockKind.CHANGE,
                _fill(templates, "changed", label=_fill(templates, f"label.{level.value}")),
            )
        )
    elif item.decision is not None:
        blocks.append(Block(BlockKind.CHANGE, _fill(templates, f"decision.{item.decision.value}")))
    if report.include_notes and item.note is not None and item.note.text.strip():
        blocks.append(Block(BlockKind.NOTE, _fill(templates, "note", text=item.note.text.strip())))
    return blocks


def build_report(report: ReportInput, templates: ReportTemplates) -> ReportDocument:
    """Build the blocks of one summary report.

    Order: title, review and playbook line, the AI line when AI text is present, the
    unchecked notice when a position is not checked, the counts, each label, Missing,
    Not covered and Suggestions. A heading is left out when its list is empty.
    """

    mode = _fill(templates, f"mode.{report.private_mode.value}")
    title = _fill(templates, "title", review=report.review_name)
    when = report.playbook_as_of.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
    has_ai = contains_ai_text(report)
    blocks: list[Block] = [
        Block(BlockKind.TITLE, title),
        Block(
            BlockKind.META,
            _fill(templates, "playbook", playbook=report.playbook_name, when=when, mode=mode),
        ),
    ]
    if has_ai:
        blocks.append(Block(BlockKind.AI_LINE, _fill(templates, "ai_line")))
    unchecked = sum(1 for item in report.items if item.decision is None)
    unchecked += sum(1 for gap in report.missing if gap.decision is None)
    if unchecked:
        blocks.append(
            Block(BlockKind.NOTICE, _fill(templates, "unchecked_notice", count=str(unchecked)))
        )
    blocks.append(Block(BlockKind.COUNTS, _counts(report, templates)))
    for level in LEVEL_ORDER:
        for item in report.items:
            if shown_level(item) is level:
                blocks.extend(_item_blocks(item, report, templates))
    if report.missing:
        blocks.append(
            Block(
                BlockKind.HEADING,
                _fill(templates, "heading.missing", count=str(len(report.missing))),
            )
        )
        blocks.extend(
            Block(BlockKind.LINE, _fill(templates, "missing_line", topic=m.topic, text=m.why))
            for m in report.missing
        )
    if report.not_covered:
        total = sum(entry.count for entry in report.not_covered)
        blocks.append(
            Block(BlockKind.HEADING, _fill(templates, "heading.not_covered", count=str(total)))
        )
        blocks.extend(
            Block(
                BlockKind.LINE,
                _fill(
                    templates, "not_covered_line", type=entry.clause_type, count=str(entry.count)
                ),
            )
            for entry in report.not_covered
        )
    if report.suggestions:
        blocks.append(Block(BlockKind.HEADING, _fill(templates, "heading.suggestions")))
        for suggestion in report.suggestions:
            line = _fill(
                templates,
                _suggestion_key(suggestion),
                clause=suggestion.clause_number or "",
                topic=suggestion.topic or "",
                text=" ".join(suggestion.after.text.split()),
            )
            if suggestion.state is SuggestionState.UNSURE:
                line = f"{line} · {_fill(templates, 'suggestion_unsure')}"
            elif suggestion.state is SuggestionState.NOT_RECHECKED:
                line = f"{line} · {_fill(templates, 'suggestion_not_rechecked')}"
            blocks.append(Block(BlockKind.LINE, line))
    return ReportDocument(
        title=title,
        blocks=tuple(blocks),
        footer=_fill(templates, "footer", mode=mode),
        has_ai_text=has_ai,
    )


def report_text(document: ReportDocument) -> str:
    """The report as plain text: one blank line between blocks, then the footer."""

    return "\n\n".join([*(block.text for block in document.blocks), document.footer]) + "\n"
