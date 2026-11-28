"""Headers and footers that repeat, marked as furniture (S5-M4-T7)."""

from collections.abc import Sequence

from clause_tracer.core import Glyph, PageBox, Span
from clause_tracer.ingest._pdf_pages import (
    FurnitureLine,
    FurniturePage,
    find_furniture,
    furniture_lines,
    furniture_spans,
)
from clause_tracer.ingest._pdf_text import PageText, build_page_text, join_pages
from clause_tracer.ingest._pdfium import open_document, read_page_records
from clause_tracer.ingest._thresholds import FURNITURE_BAND
from clause_tracer.ingest.tests.builders.pdf import header_footer_pages

WORDS = ("One", "Two", "Three")
HEIGHT = 792.0
TOP_BAND = FURNITURE_BAND * HEIGHT
BOTTOM_BAND = (1 - FURNITURE_BAND) * HEIGHT


def _line(text: str, *, start: int = 0, top: float = 740.0, bottom: float = 750.0) -> FurnitureLine:
    return FurnitureLine(text=text, start=start, end=start + len(text), top=top, bottom=bottom)


def _page(number: int, *lines: FurnitureLine) -> FurniturePage:
    return FurniturePage(page=number, height=HEIGHT, lines=lines)


def _header(text: str, *, start: int = 0) -> FurnitureLine:
    return _line(text, start=start, top=20.0, bottom=30.0)


def _body(text: str, *, start: int = 0) -> FurnitureLine:
    return _line(text, start=start, top=400.0, bottom=410.0)


def _pages_with(line: FurnitureLine, count: int) -> list[FurniturePage]:
    return [_page(number, line) for number in range(1, count + 1)]


def test_footer_on_every_page() -> None:
    triples = find_furniture(_pages_with(_line("Page 3 of 12"), 12))

    assert triples == tuple((number, 0, 12) for number in range(1, 13))


def test_page_number_digit_run_folds_to_one_marker() -> None:
    pages = [_page(number, _line(f"Page {number} of 12")) for number in range(1, 13)]

    triples = find_furniture(pages)

    assert len(triples) == 12
    assert {page for page, _start, _end in triples} == set(range(1, 13))


def test_header_missing_on_page_one() -> None:
    pages = [_page(1, _body("Body"))]
    pages.extend(
        _page(number, _header("Services Agreement"), _body("Body")) for number in range(2, 13)
    )

    triples = find_furniture(pages)

    assert [page for page, _start, _end in triples] == list(range(2, 13))


def test_half_is_inclusive() -> None:
    six = [
        _page(number, _header("Services Agreement") if number <= 6 else _body("Body"))
        for number in range(1, 13)
    ]
    five = [
        _page(number, _header("Services Agreement") if number <= 5 else _body("Body"))
        for number in range(1, 13)
    ]

    assert len(find_furniture(six)) == 6
    assert find_furniture(five) == ()


def test_three_page_floor() -> None:
    two = _pages_with(_header("Services Agreement"), 2)
    three = _pages_with(_header("Services Agreement"), 3)

    assert find_furniture(two) == ()
    assert len(find_furniture(three)) == 3


def test_one_and_two_page_documents_have_none() -> None:
    assert find_furniture([_page(1, _header("Services Agreement"))]) == ()
    assert find_furniture(_pages_with(_header("Services Agreement"), 2)) == ()


def test_chapter_header_is_a_known_miss() -> None:
    pages = [
        _page(number, _header(f"Chapter {WORDS[(number - 1) // 4]}")) for number in range(1, 13)
    ]

    assert find_furniture(pages) == ()


def test_body_line_repeated_mid_page_is_not_furniture() -> None:
    assert find_furniture(_pages_with(_body("Body line"), 12)) == ()


def test_band_line_in_a_tight_margin_is_a_known_false_positive() -> None:
    pages = [
        _page(number, _line("Fee: GBP 1,037") if number <= 6 else _body("Body"))
        for number in range(1, 13)
    ]

    assert len(find_furniture(pages)) == 6


def test_footer_with_a_changing_figure_is_a_known_false_positive() -> None:
    pages = [_page(number, _line(f"Total due: GBP {number * 137}")) for number in range(1, 13)]

    triples = find_furniture(pages)

    assert len(triples) == 12


def _text_page(runs: Sequence[tuple[str, float]], *, top: float) -> PageText:
    """A page text whose glyphs sit at the given x positions on one line."""
    characters: list[str] = []
    char_map: list[int | None] = []
    glyphs: list[Glyph] = []
    for run, x in runs:
        for offset, character in enumerate(run):
            characters.append(character)
            char_map.append(len(glyphs))
            left = x + 8.0 * offset
            glyphs.append(
                Glyph(
                    page=1,
                    box=PageBox(page=1, x0=left, top=top, x1=left + 8.0, bottom=top + 10.0),
                )
            )
    return PageText(
        text="".join(characters),
        char_map=tuple(char_map),
        glyphs=tuple(glyphs),
        undecodable=(),
        record_of_char=tuple(range(len(characters))),
    )


def test_title_and_roman_number_are_two_lines() -> None:
    pages = []
    for number in range(1, 4):
        text = _text_page((("Services", 72.0), ("i" * number, 500.0)), top=20.0)
        lines = furniture_lines(text)
        assert len(lines) == 2
        assert lines[0].text == "Services"
        assert lines[1].text == "i" * number
        pages.append(FurniturePage(page=number, height=HEIGHT, lines=lines))

    triples = find_furniture(pages)

    assert triples == tuple((number, 0, 8) for number in range(1, 4))


def test_odd_and_even_headers() -> None:
    pages = [
        _page(number, _header("Odd header" if number % 2 else "Even header"))
        for number in range(1, 13)
    ]

    triples = find_furniture(pages)

    assert len(triples) == 12


def test_a_line_counts_once_per_page() -> None:
    pages = [_page(number, _line("Page 3 of 12"), _line("Page 3 of 12")) for number in range(1, 7)]

    triples = find_furniture(pages)

    assert len(triples) == 12


def test_spans_are_in_document_offsets() -> None:
    triples = ((1, 5, 10), (2, 3, 8))

    spans = furniture_spans(triples, [0, 100, 200])

    assert spans == (Span(start=5, end=10), Span(start=103, end=108))


def _texts_of(data: bytes) -> tuple[list[PageText], list[float]]:
    document = open_document(data)
    try:
        texts: list[PageText] = []
        heights: list[float] = []
        for number in range(1, document.page_count + 1):
            frame, records = read_page_records(document, number)
            texts.append(build_page_text(number, records))
            heights.append(frame.y1 - frame.y0)
    finally:
        document.close()
    return texts, heights


def _starts(texts: Sequence[PageText]) -> list[int]:
    starts: list[int] = []
    offset = 0
    for page in texts:
        starts.append(offset)
        offset += len(page.text) + 1
    return starts


def test_header_footer_pages_fixture() -> None:
    texts, heights = _texts_of(header_footer_pages(12).data)
    lines = [furniture_lines(page) for page in texts]
    pages = [
        FurniturePage(page=number, height=heights[number - 1], lines=tuple(page_lines))
        for number, page_lines in enumerate(lines, start=1)
    ]

    triples = find_furniture(pages)
    spans = furniture_spans(triples, _starts(texts))
    text = join_pages(texts)[0]
    found = [text[span.start : span.end] for span in spans]

    for number in range(1, 13):
        assert "Services Agreement" in found
        assert f"Page {number} of 12" in found
    assert not any(line.startswith("Body") for line in found)

    page_one = {line.text: line for line in lines[0]}
    header = page_one["Services Agreement"]
    footer = page_one["Page 1 of 12"]
    body = page_one["Body 1."]
    height = heights[0]

    assert header.bottom <= FURNITURE_BAND * height
    assert footer.top >= (1 - FURNITURE_BAND) * height
    assert body.bottom > FURNITURE_BAND * height
    assert body.top < (1 - FURNITURE_BAND) * height
