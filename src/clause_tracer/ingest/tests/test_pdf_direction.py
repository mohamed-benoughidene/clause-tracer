"""Sideways text is read as whole lines (S5-M4-T18)."""

from clause_tracer.ingest import read_pdf_file
from clause_tracer.ingest.tests.builders.pdf import (
    PageSpec,
    Text,
    _raw_page,
    build_pdf,
)

SIDEWAYS_LINES = (
    b"q 0 1 -1 0 300 200 cm BT /F1 12 Tf 0 0 Td (Minimum Warranty Sum) Tj 0 -20 Td "
    b"(Maximum amount) Tj ET Q"
)
MARGIN_STAMP = (
    b"BT /F1 12 Tf 1 0 0 1 72 720 Tm (The Customer pays.) Tj 0 1 -1 0 40 200 Tm "
    b"(Warranty margin stamp) Tj 1 0 0 1 72 700 Tm (Next line.) Tj ET"
)
SIDEWAYS_SUPERSCRIPT = (
    b"BT /F1 12 Tf 0 1 -1 0 100 100 Tm (Warranty) Tj 4 Ts (2) Tj 0 Ts ( ends.) Tj ET"
)
SIDEWAYS_GAP = b"BT /F1 12 Tf 0 1 -1 0 100 100 Tm [(Warranty) -600 (sum)] TJ ET"


def _text(content: bytes) -> str:
    return read_pdf_file(_raw_page(content), name="t.pdf").text


def test_sideways_lines_read_whole() -> None:
    assert _text(SIDEWAYS_LINES) == "Minimum Warranty Sum\nMaximum amount"


def test_margin_stamp_is_its_own_line() -> None:
    assert _text(MARGIN_STAMP) == "The Customer pays.\nWarranty margin stamp\nNext line."


def test_sideways_superscript_stays_on_its_line() -> None:
    assert _text(SIDEWAYS_SUPERSCRIPT) == "Warranty2 ends."


def test_sideways_gap_gives_one_space() -> None:
    assert _text(SIDEWAYS_GAP) == "Warranty sum"


def test_rotated_page_keeps_wide_letters_together() -> None:
    built = build_pdf(
        [PageSpec(items=(Text(x=72.0, baseline=720.0, text="Minimum Warranty Sum"),), rotate=90)]
    )

    assert read_pdf_file(built.data, name="t.pdf").text == "Minimum Warranty Sum"
