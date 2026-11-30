"""The highlight pictures of the PDF reading table (S5-M6-T3).

Each picture renders one page at scale 1 in greyscale, masks the boxes of
one span, and compares the mask with a saved picture. The composite beside
the mask is what a person opens to look at. The pictures are made on Linux
only: the renderer's pixels are not the same on every system.
"""

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pypdfium2
import pytest

from clause_tracer.core import Document, HiddenReason, PageBox
from clause_tracer.ingest import read_pdf_file, split_clauses
from clause_tracer.ingest.tests.builders.pdf import (
    cropped_visible_page,
    header_footer_pages,
    ligature_page,
    plain_page,
    rotated_page,
    white_text_page,
)
from clause_tracer.ingest.tests.pictures import (
    composite,
    decode_png,
    encode_png,
    highlight_mask,
    span_boxes,
)

PICTURES: Final[Path] = Path(__file__).parent / "goldens" / "pictures"
SAMPLE: Final[Path] = Path(__file__).parent.parent / "samples" / "developer-agreement.pdf"
SKIP = pytest.mark.skipif(
    sys.platform != "linux" or os.environ.get("CLAUSE_TRACER_SKIP_PICTURES") == "1",
    reason="highlight pictures are Linux only",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Picture:
    """One page, the bytes of its PDF, and the span to highlight."""

    name: str
    data: Callable[[], bytes]
    boxes: Callable[[Document], tuple[PageBox, ...]]
    page: int = 1


def _sample_data() -> bytes:
    return SAMPLE.read_bytes()


def _sentence_of_2_2(document: Document) -> tuple[PageBox, ...]:
    clause = next(clause for clause in split_clauses(document) if clause.number == "2.2")
    sentence = clause.sentences[0]
    return span_boxes(document, document.text[sentence.span.start : sentence.span.end])


def _white_line(document: Document) -> tuple[PageBox, ...]:
    finding = next(
        finding for finding in document.hidden if finding.reason is HiddenReason.LOW_CONTRAST
    )
    return finding.boxes


def _footer_line(document: Document) -> tuple[PageBox, ...]:
    return span_boxes(document, "Page 1 of 3")


def _word(word: str) -> Callable[[Document], tuple[PageBox, ...]]:
    def find(document: Document) -> tuple[PageBox, ...]:
        return span_boxes(document, word)

    return find


PICTURES_TO_MAKE: Final[tuple[Picture, ...]] = (
    Picture(
        name="plain_page",
        data=lambda: plain_page(("Hello",)).data,
        boxes=_word("Hello"),
    ),
    Picture(
        name="ligature_page",
        data=lambda: ligature_page().data,
        boxes=_word("fi"),
    ),
    Picture(
        name="rotated_page_90",
        data=lambda: rotated_page(90).data,
        boxes=_word("Rotated"),
    ),
    Picture(
        name="rotated_page_180",
        data=lambda: rotated_page(180).data,
        boxes=_word("Rotated"),
    ),
    Picture(
        name="rotated_page_270",
        data=lambda: rotated_page(270).data,
        boxes=_word("Rotated"),
    ),
    Picture(
        name="cropped_visible_page",
        data=lambda: cropped_visible_page().data,
        boxes=_word("Cropped"),
    ),
    Picture(
        name="white_text_page",
        data=lambda: white_text_page().data,
        boxes=_white_line,
    ),
    Picture(
        name="header_footer",
        data=lambda: header_footer_pages(3).data,
        boxes=_footer_line,
    ),
    Picture(
        name="sample_2_2_sentence",
        data=_sample_data,
        boxes=_sentence_of_2_2,
    ),
    Picture(
        name="sample_2_2_white_line",
        data=_sample_data,
        boxes=_white_line,
    ),
)


def _render(data: bytes, page_number: int) -> tuple[bytes, int, int, int]:
    """Render one page in greyscale at scale 1; return its pixels and size."""
    pdf = pypdfium2.PdfDocument(data)
    page = pdf[page_number - 1]
    bitmap = page.render(scale=1, grayscale=True, no_smoothtext=True)
    try:
        return (
            bytes(bitmap.buffer),
            int(bitmap.width),
            int(bitmap.height),
            int(bitmap.stride),
        )
    finally:
        bitmap.close()
        page.close()
        pdf.close()


@SKIP
@pytest.mark.parametrize("picture", PICTURES_TO_MAKE, ids=[item.name for item in PICTURES_TO_MAKE])
def test_highlight_mask_matches_its_picture(picture: Picture, pytestconfig: pytest.Config) -> None:
    document = read_pdf_file(picture.data(), name=f"{picture.name}.pdf")
    pixels, width, height, stride = _render(picture.data(), picture.page)
    mask = highlight_mask(width, height, picture.boxes(document))

    mask_path = PICTURES / f"{picture.name}.mask.png"
    composite_path = PICTURES / f"{picture.name}.png"
    if pytestconfig.getoption("--update-goldens"):
        PICTURES.mkdir(parents=True, exist_ok=True)
        mask_path.write_bytes(encode_png(mask, width, height))
        composite_path.write_bytes(
            encode_png(composite(pixels, width, height, stride, mask), width, height)
        )
        return

    expected, expected_width, expected_height = decode_png(mask_path.read_bytes())

    assert (expected_width, expected_height) == (width, height)
    assert expected == mask
