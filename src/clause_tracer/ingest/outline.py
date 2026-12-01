"""Render an outline of a document's clauses and sentences (S2-M4-T2).

The lines are tab-separated so a person can read them, and so a golden file
can hold them exactly. Not exported from `ingest`.
"""

from typing import Final

from clause_tracer.core import Clause, Document, Span

PREVIEW_CHARACTERS: Final[int] = 60


def _preview(text: str, start: int, end: int, *, full: bool) -> str:
    """The words of one span, cut to their first 60 characters unless full."""

    words = " ".join(text[start:end].split())
    if full:
        return words
    return words[:PREVIEW_CHARACTERS]


def _words(text: str) -> str:
    """The words of a text that is not part of the canonical text."""

    return " ".join(text.split())[:PREVIEW_CHARACTERS]


def _offsets(span: Span | None) -> tuple[str, str]:
    """The two offsets, or a dash for both when there is no span."""

    if span is None:
        return "-", "-"
    return str(span.start), str(span.end)


def _section_lines(document: Document) -> list[str]:
    """One line for each page, finding and side text, in a fixed order."""

    lines: list[str] = []
    for page in document.pages:
        lines.append(f"page\t{page.number}\t{page.width}\t{page.height}")
    for finding in document.hidden:
        start, end = _offsets(finding.span)
        preview = (
            "-"
            if finding.span is None
            else _preview(document.text, finding.span.start, finding.span.end, full=False)
        )
        lines.append(f"hidden\t{finding.reason.value}\t{start}\t{end}\t{preview}")
    for span in document.furniture:
        preview = _preview(document.text, span.start, span.end, full=False)
        lines.append(f"furniture\t{span.start}\t{span.end}\t{preview}")
    for span in document.undecodable:
        lines.append(f"undecodable\t{span.start}\t{span.end}")
    for change in document.tracked_changes:
        start, end = _offsets(change.span)
        lines.append(
            "\t".join(
                (
                    "tracked_change",
                    change.author,
                    start,
                    end,
                    _words(change.earlier),
                    _words(change.new),
                )
            )
        )
    for item in document.side_text:
        start, end = _offsets(item.span)
        lines.append(
            "\t".join(
                (
                    "side_text",
                    item.kind.value,
                    item.ref,
                    item.author,
                    start,
                    end,
                    _words(item.text),
                )
            )
        )
    return lines


def render_outline(
    document: Document,
    clauses: tuple[Clause, ...],
    *,
    full: bool = False,
) -> str:
    """Return the document's source, numbering, warnings, clauses and sentences.

    Input:   one document and its clauses, in text order. `full` prints each
             sentence in full instead of its first 60 characters.
    Output:  one line per fact, ending with "\\n": three header lines, then a
             line for each clause and a line for each of its sentences, then
             the page, hidden, furniture, undecodable, tracked-change and
             side-text lines, each section only when it is not empty.
    Effects: none.
    """

    lines = [
        "source",
        document.source.kind.value,
        str(document.source.size),
        document.source.sha256,
    ]
    outline = ["\t".join(lines)]
    numbering = clauses[0].numbering_source if clauses else "-"
    outline.append(f"numbering\t{numbering}")
    warning_codes = ",".join(warning.code for warning in document.warnings) or "-"
    outline.append(f"warnings\t{warning_codes}")
    for clause in clauses:
        outline.append(
            "\t".join(
                (
                    clause.id,
                    clause.number or "-",
                    f"level {clause.level}",
                    clause.parent_id or "-",
                    f"{clause.span.start}-{clause.span.end}",
                    clause.heading or "-",
                )
            )
        )
        for sentence in clause.sentences:
            outline.append(
                "\t".join(
                    (
                        f"  {sentence.id}",
                        f"{sentence.span.start}-{sentence.span.end}",
                        _preview(
                            document.text,
                            sentence.span.start,
                            sentence.span.end,
                            full=full,
                        ),
                    )
                )
            )
    outline.extend(_section_lines(document))
    return "\n".join(outline) + "\n"
