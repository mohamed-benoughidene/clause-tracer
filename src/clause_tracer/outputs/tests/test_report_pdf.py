"""The report as a PDF, drawn with ReportLab (S11-M5-T6)."""

from io import BytesIO
from typing import Any

import pdfplumber
import pikepdf
import pytest

from clause_tracer.core import Level
from clause_tracer.outputs.report_layout import Block, BlockKind, ReportDocument, Run
from clause_tracer.outputs.report_pdf import render_pdf

TITLE = "Review report"
FOOTER = "Private mode: on · Not legal advice. Check every result yourself."
AUTHOR = "Clause Tracer"


def _document(*blocks: Block, has_ai_text: bool = False) -> ReportDocument:
    return ReportDocument(
        title=TITLE,
        blocks=tuple(blocks),
        footer=FOOTER,
        has_ai_text=has_ai_text,
    )


def _page_texts(pdf: bytes) -> list[str]:
    with pdfplumber.open(BytesIO(pdf)) as opened:
        return [page.extract_text() or "" for page in opened.pages]


def _page_words(pdf: bytes) -> list[list[dict[str, Any]]]:
    with pdfplumber.open(BytesIO(pdf)) as opened:
        return [page.extract_words() for page in opened.pages]


def test_the_pdf_has_the_footer_on_every_page() -> None:
    blocks: list[Block] = []
    for number in range(40):
        blocks.extend(
            [
                Block(BlockKind.ITEM, f"item {number}"),
                Block(BlockKind.QUOTE, "“A quote of the contract.”"),
                Block(BlockKind.WHY, "A reason that the code wrote."),
            ]
        )

    pages = _page_texts(render_pdf(_document(*blocks), author=AUTHOR).pdf)

    assert len(pages) > 1
    for text in pages:
        assert FOOTER in text


def test_the_ai_line_is_on_every_page() -> None:
    long_line = "AI-MARKER-START " + " ".join(["word"] * 25) + " AI-MARKER-END"
    with_ai = _document(
        Block(BlockKind.AI_LINE, long_line),
        *[Block(BlockKind.LINE, f"line {number}") for number in range(120)],
        has_ai_text=True,
    )
    without_ai = _document(*[Block(BlockKind.LINE, f"line {number}") for number in range(120)])

    pdf = render_pdf(with_ai, author=AUTHOR).pdf
    pages = _page_texts(pdf)
    assert len(pages) > 1
    for text in pages:
        assert "AI-MARKER-START" in text
        assert "AI-MARKER-END" in text
    for words in _page_words(pdf):
        ai_tops = [float(word["top"]) for word in words if "AI-MARKER" in str(word["text"])]
        footer_tops = [float(word["top"]) for word in words if str(word["text"]) == "Private"]
        assert ai_tops
        assert footer_tops
        assert max(ai_tops) < min(footer_tops)

    plain = _page_texts(render_pdf(without_ai, author=AUTHOR).pdf)
    assert all("AI-MARKER" not in text for text in plain)


def test_tags_and_ampersands_are_drawn_as_written() -> None:
    document = _document(Block(BlockKind.QUOTE, "“Payment is due within <b>60</b> days & more.”"))

    text = _page_texts(render_pdf(document, author=AUTHOR).pdf)[0]

    assert "<b>60</b> days & more" in text


def test_a_highlight_is_drawn() -> None:
    document = _document(
        Block(
            BlockKind.CONTRACT,
            "Pay within 60 days.",
            (
                Run(text="Pay within ", level=None, is_marker=False),
                Run(text="60 days", level=Level.WALK_AWAY, is_marker=False),
                Run(text=".", level=None, is_marker=False),
            ),
        )
    )

    pdf = render_pdf(document, author=AUTHOR).pdf

    with pdfplumber.open(BytesIO(pdf)) as opened:
        colors = [
            tuple(rect["non_stroking_color"])
            for page in opened.pages
            for rect in page.rects
            if rect["non_stroking_color"] is not None
        ]
    assert any(color == pytest.approx((0.972549, 0.890196, 0.882353)) for color in colors)


def test_the_contract_text_is_escaped() -> None:
    line = "a <b>x</b> & y"
    document = _document(
        Block(BlockKind.CONTRACT, line, (Run(text=line, level=None, is_marker=False),))
    )

    text = _page_texts(render_pdf(document, author=AUTHOR).pdf)[0]

    assert line in text


def test_the_title_and_the_author_are_set() -> None:
    pdf = render_pdf(_document(Block(BlockKind.LINE, "one line")), author=AUTHOR).pdf

    with pikepdf.open(BytesIO(pdf)) as document:
        assert str(document.docinfo["/Title"]) == TITLE
        assert str(document.docinfo["/Author"]) == AUTHOR


def test_the_pdf_title_is_not_escaped() -> None:
    document = ReportDocument(
        title="Acme & Sons <draft>",
        blocks=(Block(BlockKind.LINE, "one line"),),
        footer=FOOTER,
        has_ai_text=False,
    )
    pdf = render_pdf(document, author=AUTHOR).pdf

    with pikepdf.open(BytesIO(pdf)) as opened:
        assert str(opened.docinfo["/Title"]) == "Acme & Sons <draft>"


def test_the_fonts_are_embedded() -> None:
    document = _document(
        Block(BlockKind.TITLE, "A title"),
        Block(BlockKind.ITEM, "An item"),
        Block(BlockKind.LINE, "A line"),
    )
    pdf = render_pdf(document, author=AUTHOR).pdf

    with pikepdf.open(BytesIO(pdf)) as opened:
        fonts = opened.pages[0]["/Resources"]["/Font"]
        names = {str(font["/BaseFont"]) for font in fonts.values()}
        assert names == {"/Helvetica", "/AAAAAA+DejaVuSans", "/AAAAAA+DejaVuSans-Bold"}
        for font in fonts.values():
            if "DejaVu" in str(font["/BaseFont"]):
                descriptor = font["/FontDescriptor"]
                assert "/FontFile2" in descriptor

    with pdfplumber.open(BytesIO(pdf)) as opened:
        used = {character["fontname"] for character in opened.pages[0].chars}
    assert used <= {"AAAAAA+DejaVuSans", "AAAAAA+DejaVuSans-Bold"}


def test_a_missing_character_is_replaced_and_listed() -> None:
    document = _document(Block(BlockKind.ITEM, "\u0600 topic"))

    rendered = render_pdf(document, author=AUTHOR)

    assert rendered.missing_characters == ("\u0600",)
    assert "\ufffd" in _page_texts(rendered.pdf)[0]


def test_the_same_input_gives_the_same_bytes() -> None:
    document = _document(Block(BlockKind.ITEM, "An item"), Block(BlockKind.LINE, "A line"))

    assert render_pdf(document, author=AUTHOR).pdf == render_pdf(document, author=AUTHOR).pdf


def test_a_report_with_no_ai_text_has_the_same_pages() -> None:
    with_ai = _document(
        Block(BlockKind.AI_LINE, "AI-MARKER"),
        Block(BlockKind.LINE, "A line"),
        has_ai_text=True,
    )
    without_ai = _document(Block(BlockKind.LINE, "A line"))

    pages_with = _page_texts(render_pdf(with_ai, author=AUTHOR).pdf)
    pages_without = _page_texts(render_pdf(without_ai, author=AUTHOR).pdf)

    assert len(pages_with) == len(pages_without)
    assert all("AI-MARKER" not in text for text in pages_without)
