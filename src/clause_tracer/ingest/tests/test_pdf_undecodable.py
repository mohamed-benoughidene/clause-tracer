"""Pages whose characters cannot be read (S5-M4-T5)."""

from collections.abc import Iterator
from contextlib import contextmanager

from clause_tracer.core import Span
from clause_tracer.ingest._pdf_pages import undecodable_pages
from clause_tracer.ingest._pdf_text import PageText, build_page_text, join_pages
from clause_tracer.ingest._pdfium import open_document, read_page_records
from clause_tracer.ingest.tests.builders.pdf import (
    identity_h_page,
    tounicode_fffd_page,
    tounicode_noncharacter_page,
)


@contextmanager
def _page_text(data: bytes) -> Iterator[PageText]:
    document = open_document(data)
    try:
        _frame, records = read_page_records(document, 1)
    finally:
        document.close()
    yield build_page_text(1, records)


def _page(text: str, undecodable: tuple[Span, ...] = ()) -> PageText:
    return PageText(
        text=text,
        char_map=(None,) * len(text),
        glyphs=(),
        undecodable=undecodable,
        record_of_char=(None,) * len(text),
    )


def test_exactly_one_in_twenty_is_not_over() -> None:
    one = _page("a" * 20, (Span(start=0, end=1),))
    two = _page("a" * 20, (Span(start=0, end=2),))

    assert undecodable_pages([one]) == ()
    assert undecodable_pages([two]) == (1,)


def test_page_without_text_is_never_listed() -> None:
    assert undecodable_pages([_page("")]) == ()
    assert undecodable_pages([_page("   \n\t")]) == ()


def test_white_space_is_not_counted() -> None:
    # Twenty letters among many spaces: one unreadable letter is one in twenty.
    text = " ".join("a" * 20)
    page = _page(text, (Span(start=0, end=1),))

    assert undecodable_pages([page]) == ()


def test_pages_are_numbered_from_1() -> None:
    plain = _page("a" * 20)
    broken = _page("a" * 20, (Span(start=0, end=2),))

    assert undecodable_pages([plain, broken]) == (2,)


def test_spans_merge_where_they_touch() -> None:
    first = _page("ab", (Span(start=0, end=1),))
    second = _page("cd", (Span(start=0, end=1),))
    touching = _page("abc", (Span(start=0, end=1), Span(start=1, end=2)))

    _text, _map, _glyphs, undecodable = join_pages([first, second, touching])

    assert undecodable == (
        Span(start=0, end=1),
        Span(start=3, end=4),
        Span(start=6, end=8),
    )


def test_identity_h_font_without_tounicode_is_undecodable() -> None:
    with _page_text(identity_h_page().data) as page:
        spans = page.undecodable
        covered = {index for span in spans for index in range(span.start, span.end)}

        assert page.text == "AB"
        assert covered == {0, 1}
        assert undecodable_pages([page]) == (1,)


def test_tounicode_to_fffd() -> None:
    with _page_text(tounicode_fffd_page().data) as page:
        assert page.text == "\ufffd"
        assert page.undecodable == (Span(start=0, end=1),)
        assert undecodable_pages([page]) == (1,)


def test_tounicode_to_a_noncharacter() -> None:
    with _page_text(tounicode_noncharacter_page().data) as page:
        assert page.text == "\ufffd"
        assert page.undecodable == (Span(start=0, end=1),)
        assert undecodable_pages([page]) == (1,)
