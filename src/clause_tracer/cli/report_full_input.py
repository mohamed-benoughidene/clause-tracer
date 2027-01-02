"""Build a `FullReportInput` from the pieces of a review (S11-M7-T3, Spec 4.7).

Input:   the pieces and the `ReportInput` that `build_report_input` made from them.
Output:  the summary, the real contract text and one mark for each placed quote.
Effects: none.
"""

from clause_tracer.cli.review_parts import ReviewParts
from clause_tracer.core import (
    FullReportInput,
    ReportInput,
    ReportMark,
    counts_as_missing,
)


def build_full_report_input(parts: ReviewParts, summary: ReportInput) -> FullReportInput:
    """The full report input.

    A position that the contract does not mention has no mark. Every other position
    gets one mark for each confirmed quote that was placed on the page (ADR 0012);
    a quote that was not placed, or whose span is empty, gets none, and the key of the
    report says that no quote is marked for it. Marks are in order of their start.
    """

    shown = {item.position_id for item in summary.items}
    marks: list[ReportMark] = []
    for label_input, label in zip(parts.inputs, parts.labels, strict=True):
        is_missing = counts_as_missing(label_input.position, label_input.match)
        if is_missing or label.position_id not in shown:
            continue
        for evidence in label.evidence:
            if evidence.placed and evidence.quote.start < evidence.quote.end:
                marks.append(
                    ReportMark(
                        position_id=label.position_id,
                        start=evidence.quote.start,
                        end=evidence.quote.end,
                    )
                )
    marks.sort(key=lambda mark: (mark.start, mark.end, mark.position_id))
    return FullReportInput(summary=summary, contract_text=parts.document.text, marks=tuple(marks))
