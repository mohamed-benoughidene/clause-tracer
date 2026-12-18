"""The report as a PDF, drawn with ReportLab (ADR 0007, Spec 4.7).

Every text is plain text: it is escaped before ReportLab reads it as markup, so a
tag or an ampersand in a contract quote is drawn as it is written.
"""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Final
from xml.sax.saxutils import escape

from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate

from clause_tracer.core import Level
from clause_tracer.outputs.report_layout import Block, BlockKind, ReportDocument

FONT_FOLDER: Final[Path] = Path(__file__).resolve().parent / "fonts"
REGULAR: Final[str] = "DejaVuSans"
BOLD: Final[str] = "DejaVuSans-Bold"
REPLACEMENT: Final[str] = chr(0xFFFD)
HIGHLIGHT: Final[dict[Level, str]] = {
    Level.WALK_AWAY: "#F8E3E1",
    Level.UNSURE: "#FCEFD2",
    Level.ACCEPTABLE: "#E3ECF8",
    Level.PREFERRED: "#E3F1E7",
}
LEGAL_LINE_MARGIN: Final[float] = 14 * mm
AI_LINE_HEIGHT: Final[float] = 4 * mm
TEXT_WIDTH: Final[float] = A4[0] - 40 * mm


@dataclass(frozen=True, slots=True)
class RenderedReport:
    """The PDF bytes, and the characters that the font cannot draw."""

    pdf: bytes
    missing_characters: tuple[str, ...]


def _register_fonts() -> None:
    if REGULAR not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(REGULAR, str(FONT_FOLDER / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont(BOLD, str(FONT_FOLDER / "DejaVuSans-Bold.ttf")))


def _missing(text: str) -> tuple[str, ...]:
    face = pdfmetrics.getFont(REGULAR).face
    return tuple(
        dict.fromkeys(ch for ch in text if ch not in "\n\t" and ord(ch) not in face.charToGlyph)
    )


def _styles() -> dict[BlockKind, ParagraphStyle]:
    base = ParagraphStyle("base", fontName=REGULAR, fontSize=10, leading=14, alignment=TA_LEFT)
    bold = ParagraphStyle("bold", parent=base, fontName=BOLD)
    return {
        BlockKind.TITLE: ParagraphStyle(
            "title", parent=bold, fontSize=16, leading=20, spaceAfter=4
        ),
        BlockKind.META: ParagraphStyle("meta", parent=base, spaceAfter=8),
        BlockKind.AI_LINE: ParagraphStyle("ai", parent=base, spaceAfter=8),
        BlockKind.NOTICE: ParagraphStyle("notice", parent=base, spaceAfter=8),
        BlockKind.COUNTS: ParagraphStyle("counts", parent=bold, spaceAfter=10),
        BlockKind.HEADING: ParagraphStyle("heading", parent=bold, spaceBefore=10, spaceAfter=4),
        BlockKind.ITEM: ParagraphStyle("item", parent=bold, spaceBefore=8),
        BlockKind.QUOTE: ParagraphStyle("quote", parent=base, leftIndent=10),
        BlockKind.WHY: ParagraphStyle("why", parent=base, leftIndent=10),
        BlockKind.CHANGE: ParagraphStyle("change", parent=base, leftIndent=10),
        BlockKind.NOTE: ParagraphStyle("note", parent=base, leftIndent=10),
        BlockKind.LINE: ParagraphStyle("line", parent=base, spaceAfter=3),
        BlockKind.CONTRACT: ParagraphStyle("contract", parent=base, leading=16, spaceAfter=4),
    }


def render_pdf(document: ReportDocument, *, author: str) -> RenderedReport:
    """Draw the report. The footer is on every page, and the title and author are set.

    When the report has an AI line, it is also drawn above the footer on every page.

    A character that DejaVu Sans lacks is drawn as the replacement character and is
    listed in `missing_characters`, so the caller can warn.
    """

    _register_fonts()
    everything = "\n".join([document.title, document.footer, *(b.text for b in document.blocks)])
    missing = _missing(everything)

    def plain(text: str) -> str:
        for character in missing:
            text = text.replace(character, REPLACEMENT)
        return text

    def safe(text: str) -> str:
        return escape(plain(text))

    def markup(block: Block) -> str:
        if not block.runs:
            return safe(block.text)
        pieces: list[str] = []
        for run in block.runs:
            text = safe(run.text)
            if run.is_marker:
                text = f"<b>{text}</b>"
            elif run.level is not None:
                text = f'<font backColor="{HIGHLIGHT[run.level]}">{text}</font>'
            pieces.append(text)
        return "".join(pieces)

    styles = _styles()
    story = [Paragraph(markup(block), styles[block.kind]) for block in document.blocks]
    footer = plain(document.footer)
    ai_texts = [plain(block.text) for block in document.blocks if block.kind is BlockKind.AI_LINE]
    ai_lines = simpleSplit(ai_texts[0], REGULAR, 8, TEXT_WIDTH) if ai_texts else []
    buffer = BytesIO()

    def draw_footer(canvas: Canvas, doc: SimpleDocTemplate) -> None:
        canvas.saveState()
        canvas.setFont(REGULAR, 8)
        canvas.drawString(20 * mm, 10 * mm, footer)
        for number, line in enumerate(reversed(ai_lines), start=1):
            canvas.drawString(20 * mm, 10 * mm + number * AI_LINE_HEIGHT, line)
        canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, str(doc.page))
        canvas.restoreState()

    template = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=LEGAL_LINE_MARGIN + 6 * mm + len(ai_lines) * AI_LINE_HEIGHT,
        title=plain(document.title),
        author=author,
        invariant=1,
    )
    template.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    return RenderedReport(pdf=buffer.getvalue(), missing_characters=missing)
