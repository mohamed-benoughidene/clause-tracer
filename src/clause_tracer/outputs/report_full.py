"""The full-contract report: the whole contract with highlights and a key (Spec 4.7).

Input:   a `FullReportInput` and the report templates.
Output:  a `ReportDocument`: the head of the summary, the contract with its marks, a key,
         then Missing, Not covered and Suggestions.
Effects: none.
"""

from typing import Final

from clause_tracer.core import FullReportInput, Level, PositionId
from clause_tracer.outputs.report_layout import (
    LEVEL_ORDER,
    Block,
    BlockKind,
    ReportDocument,
    ReportTemplates,
    Run,
    build_report,
    shown_level,
)

FULL_REQUIRED_ENTRIES: Final[frozenset[str]] = frozenset(
    {"heading.contract", "heading.key", "mark", "key_line", "key_line.not_marked"}
)
HEAD_KINDS: Final[frozenset[BlockKind]] = frozenset(
    {BlockKind.TITLE, BlockKind.META, BlockKind.AI_LINE, BlockKind.NOTICE, BlockKind.COUNTS}
)
WORSE_FIRST: Final[dict[Level, int]] = {level: rank for rank, level in enumerate(LEVEL_ORDER)}


def _paragraphs(text: str) -> list[tuple[int, int]]:
    """The start and end of each line that holds a visible character."""

    spans: list[tuple[int, int]] = []
    start = 0
    for line in text.split("\n"):
        end = start + len(line)
        if line.strip():
            spans.append((start, end))
        start = end + 1
    return spans


def _runs(
    text: str,
    paragraph: tuple[int, int],
    marks: list[tuple[int, int, PositionId]],
    level_of: dict[PositionId, Level],
    number_of: dict[PositionId, int],
    templates: ReportTemplates,
) -> tuple[Run, ...]:
    start, end = paragraph
    cuts = {start, end}
    for mark_start, mark_end, _ in marks:
        for cut in (mark_start, mark_end):
            if start < cut < end:
                cuts.add(cut)
    ordered = sorted(cuts)
    runs: list[Run] = []
    for left, right in zip(ordered, ordered[1:], strict=False):
        covering = [m for m in marks if m[0] <= left and right <= m[1]]
        level: Level | None = None
        if covering:
            level = min((level_of[m[2]] for m in covering), key=WORSE_FIRST.__getitem__)
        runs.append(Run(text=text[left:right], level=level, is_marker=False))
        ending = sorted({number_of[m[2]] for m in marks if m[1] == right and start < m[1] <= end})
        for number in ending:
            runs.append(
                Run(text=templates["mark"].format(count=str(number)), level=None, is_marker=True)
            )
    return tuple(runs)


def build_full_report(full: FullReportInput, templates: ReportTemplates) -> ReportDocument:
    """Build the full report.

    Raises:  ValueError for a template entry that is missing, a mark that names a position
             that has no item, or a mark that ends after the contract text.
    Layout:  the summary blocks up to the counts; the heading `heading.contract`; one
             `CONTRACT` block for each line of the contract that has a visible character,
             split into runs (a run covered by a mark has the level of the worst label that
             covers it, and `[n]` follows the run where a mark of item n ends); the heading
             `heading.key` and one `LINE` for each item (`key_line`, or `key_line.not_marked`
             when no mark names it); then the blocks of the summary from its first heading
             (Missing, Not covered, Suggestions).
    """

    missing_keys = FULL_REQUIRED_ENTRIES - set(templates)
    if missing_keys:
        raise ValueError(f"missing entry: {min(missing_keys)}")
    summary = full.summary
    base = build_report(summary, templates)
    items = summary.items
    number_of = {item.position_id: index for index, item in enumerate(items, start=1)}
    level_of = {item.position_id: shown_level(item) for item in items}
    marks: list[tuple[int, int, PositionId]] = []
    for mark in full.marks:
        if mark.position_id not in number_of:
            raise ValueError("a mark names a position that has no item")
        if mark.end > len(full.contract_text):
            raise ValueError("a mark ends after the contract text")
        marks.append((mark.start, mark.end, mark.position_id))
    head = [block for block in base.blocks if block.kind in HEAD_KINDS]
    tail_from = next(
        (index for index, block in enumerate(base.blocks) if block.kind is BlockKind.HEADING),
        len(base.blocks),
    )
    blocks: list[Block] = [*head]
    blocks.append(Block(BlockKind.HEADING, templates["heading.contract"]))
    flat = full.contract_text.replace("\t", " ").replace("\r", " ")
    for paragraph in _paragraphs(flat):
        runs = _runs(flat, paragraph, marks, level_of, number_of, templates)
        blocks.append(Block(BlockKind.CONTRACT, "".join(run.text for run in runs), runs))
    blocks.append(Block(BlockKind.HEADING, templates["heading.key"]))
    marked = {position_id for _, _, position_id in marks}
    for item in items:
        key = "key_line" if item.position_id in marked else "key_line.not_marked"
        label = templates[f"label.{shown_level(item).value}"]
        if item.pencilled:
            label = f"{label} ({templates['pencilled']})"
        blocks.append(
            Block(
                BlockKind.LINE,
                templates[key].format(
                    count=str(number_of[item.position_id]), topic=item.topic, label=label
                ),
            )
        )
    blocks.extend(base.blocks[tail_from:])
    return ReportDocument(
        title=base.title, blocks=tuple(blocks), footer=base.footer, has_ai_text=base.has_ai_text
    )
