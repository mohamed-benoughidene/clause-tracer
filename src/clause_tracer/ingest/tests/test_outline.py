"""Tests for the outline a person can read (S2-M4-T2, S5-M6-T2)."""

from collections.abc import Sequence

from clause_tracer.core import (
    Document,
    FileKind,
    HiddenReason,
    HiddenText,
    Page,
    SideText,
    SideTextKind,
    SourceFile,
    Span,
    TrackedChange,
)
from clause_tracer.ingest import read_pasted_text, split_clauses
from clause_tracer.ingest.outline import render_outline

SECTIONS = frozenset({"page", "hidden", "furniture", "undecodable", "tracked_change", "side_text"})


def _document_with(
    *,
    pages: Sequence[Page] = (),
    hidden: Sequence[HiddenText] = (),
    furniture: Sequence[Span] = (),
    undecodable: Sequence[Span] = (),
    tracked_changes: Sequence[TrackedChange] = (),
    side_text: Sequence[SideText] = (),
) -> Document:
    return Document(
        schema_version=1,
        source=SourceFile(name="a.txt", kind=FileKind.TEXT, sha256="ab", size=17),
        text="1. Start\n1.1 Now. Then.",
        char_map=(),
        glyphs=(),
        pages=tuple(pages),
        furniture=tuple(furniture),
        hidden=tuple(hidden),
        undecodable=tuple(undecodable),
        tracked_changes=tuple(tracked_changes),
        warnings=(),
        side_text=tuple(side_text),
    )


def test_outline_of_a_small_contract() -> None:
    document = read_pasted_text("1. Start\n1.1 Now. Then.")
    outline = render_outline(document, split_clauses(document))

    assert outline.splitlines()[1:8] == [
        "numbering\tnumbers",
        "warnings\t-",
        "1\t1\tlevel 1\t-\t0-9\tStart",
        "  1.s1\t0-9\t1. Start",
        "1.1\t1.1\tlevel 2\t1\t9-23\t-",
        "  1.1.s1\t9-18\t1.1 Now.",
        "  1.1.s2\t18-23\tThen.",
    ]
    assert outline.splitlines()[0].startswith("source\tpasted\t23\t")


def test_preview_is_cut_at_60_characters() -> None:
    document = read_pasted_text("1. " + "a" * 200)
    outline = render_outline(document, split_clauses(document))

    preview = outline.splitlines()[4].split("\t")[2]

    assert len(preview) == 60


def test_outline_with_no_clauses() -> None:
    document = read_pasted_text("x")

    assert "numbering\t-" in render_outline(document, ()).splitlines()


def test_full_outline_does_not_cut_the_preview() -> None:
    document = read_pasted_text("a" * 200)
    outline = render_outline(document, split_clauses(document), full=True)

    assert outline.splitlines()[-1] == "  p1.s1\t0-200\t" + "a" * 200


def test_outline_prints_nothing_extra_for_text() -> None:
    document = read_pasted_text("1. Start\n1.1 Now. Then.")
    outline = render_outline(document, split_clauses(document))

    assert not any(line.split("\t")[0] in SECTIONS for line in outline.splitlines())


def test_outline_hidden_line() -> None:
    document = _document_with(
        hidden=(HiddenText(span=Span(start=0, end=5), reason=HiddenReason.LOW_CONTRAST, boxes=()),)
    )

    outline = render_outline(document, ())

    assert outline.splitlines()[-1] == "hidden\tlow_contrast\t0\t5\t1. St"


def test_outline_none_span_prints_dashes() -> None:
    document = _document_with(
        hidden=(HiddenText(span=None, reason=HiddenReason.WORD_PART_NEVER_SHOWN, boxes=()),),
        side_text=(SideText(kind=SideTextKind.HEADER, ref="rId1", author="Ann", text="Top line"),),
    )

    lines = render_outline(document, ()).splitlines()

    assert lines[-2] == "hidden\tword_part_never_shown\t-\t-\t-"
    assert lines[-1] == "side_text\theader\trId1\tAnn\t-\t-\tTop line"


def test_outline_tracked_change_line() -> None:
    document = _document_with(
        tracked_changes=(
            TrackedChange(
                earlier="60",
                new="3\n0",
                author="Ann Reviewer",
                span=Span(start=0, end=7),
            ),
        )
    )

    assert (
        render_outline(document, ()).splitlines()[-1]
        == "tracked_change\tAnn Reviewer\t0\t7\t60\t3 0"
    )


def test_outline_tracked_change_text_is_cut_at_60_characters() -> None:
    document = _document_with(
        tracked_changes=(
            TrackedChange(
                earlier="a" * 70,
                new="b" * 70,
                author="Ann",
                span=None,
            ),
        )
    )

    line = render_outline(document, ()).splitlines()[-1]

    assert line == "tracked_change\tAnn\t-\t-\t" + "a" * 60 + "\t" + "b" * 60


def test_outline_side_text_line() -> None:
    document = _document_with(
        side_text=(
            SideText(
                kind=SideTextKind.COMMENT,
                ref="0",
                author="Ann Reviewer",
                text="Check the renewal period.",
                span=Span(start=0, end=13),
            ),
        )
    )

    assert (
        render_outline(document, ()).splitlines()[-1]
        == "side_text\tcomment\t0\tAnn Reviewer\t0\t13\tCheck the renewal period."
    )


def test_outline_page_lines() -> None:
    document = _document_with(
        pages=(
            Page(number=1, width=595.2755737304688, height=841.8897705078125),
            Page(number=2, width=595.0, height=842.0),
        )
    )

    lines = render_outline(document, ()).splitlines()

    assert lines[-2:] == [
        "page\t1\t595.2755737304688\t841.8897705078125",
        "page\t2\t595.0\t842.0",
    ]


def test_outline_section_order() -> None:
    document = _document_with(
        pages=(Page(number=1, width=1.0, height=2.0),),
        hidden=(
            HiddenText(span=Span(start=0, end=5), reason=HiddenReason.INVISIBLE_TEXT, boxes=()),
        ),
        furniture=(Span(start=0, end=5),),
        undecodable=(Span(start=0, end=5),),
        tracked_changes=(
            TrackedChange(earlier="a", new="b", author="Ann", span=Span(start=0, end=5)),
        ),
        side_text=(
            SideText(
                kind=SideTextKind.COMMENT,
                ref="0",
                author="Ann",
                text="note",
                span=Span(start=0, end=5),
            ),
        ),
    )

    outline = render_outline(document, ())

    assert [line.split("\t")[0] for line in outline.splitlines()[3:]] == [
        "page",
        "hidden",
        "furniture",
        "undecodable",
        "tracked_change",
        "side_text",
    ]
