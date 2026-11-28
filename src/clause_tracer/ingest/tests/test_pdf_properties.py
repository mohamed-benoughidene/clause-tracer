"""Invariants 1 and 6 over generated PDFs (S5-M4-T9)."""

from hypothesis import given

from clause_tracer.core import Document
from clause_tracer.ingest.pdf import read_pdf_file
from clause_tracer.ingest.tests.builders.pdf import BuiltPdf
from clause_tracer.ingest.tests.strategies import pdf_pages


def _read(built: BuiltPdf) -> Document:
    return read_pdf_file(built.data, name="a.pdf")


@given(built=pdf_pages())
def test_invariant_1_offset_chain(built: BuiltPdf) -> None:
    document = _read(built)

    assert len(document.char_map) == len(document.text)
    assert all(entry is None or entry < len(document.glyphs) for entry in document.char_map)
    entries = [entry for entry in document.char_map if entry is not None]
    assert entries == sorted(entries)
    for index, entry in enumerate(document.char_map):
        if entry is None:
            assert document.text[index] in (" ", "\n")
    for glyph in document.glyphs:
        assert glyph.page == glyph.box.page


@given(built=pdf_pages())
def test_every_char_is_placed_once(built: BuiltPdf) -> None:
    document = _read(built)

    placed = "".join(item.char for item in built.placed)
    with_a_glyph = "".join(
        document.text[index] for index, entry in enumerate(document.char_map) if entry is not None
    )

    assert with_a_glyph == placed
    assert len({entry for entry in document.char_map if entry is not None}) == len(document.glyphs)


@given(built=pdf_pages())
def test_invariant_6_boxes_on_their_page(built: BuiltPdf) -> None:
    document = _read(built)
    pages = {page.number: page for page in document.pages}

    for glyph in document.glyphs:
        page = pages[glyph.page]
        assert glyph.box.x0 >= -0.5
        assert glyph.box.x1 <= page.width + 0.5
        assert glyph.box.top >= -0.5
        assert glyph.box.bottom <= page.height + 0.5


@given(built=pdf_pages())
def test_text_is_deterministic(built: BuiltPdf) -> None:
    assert _read(built) == _read(built)
