"""The hidden-item limit of one document (S5-M6-T9).

One hidden item is one finding or one box of a finding: a finding with `n`
boxes is `1 + n` items. One limit covers the findings of every reader, and
a document over it is refused; the findings are never cut.
"""

import pytest

from clause_tracer.core import HiddenReason, HiddenText, InputTooLargeError, PageBox, Span
from clause_tracer.ingest import read_pasted_text, read_pdf_file, read_word_file
from clause_tracer.ingest._hidden_items import item_count
from clause_tracer.ingest._unicode_checks import find_invisible
from clause_tracer.ingest.tests.builders.pdf import (
    PageSpec,
    Text,
    build_pdf,
    mixed_ocr_scan_pages,
)
from clause_tracer.ingest.tests.builders.word import build_docx, p, r

TWO_HIDDEN_CHARACTERS = "a\u200bb c\u200bd"


def _set_limit(monkeypatch: pytest.MonkeyPatch, limit: int) -> None:
    """Set the hidden-item limit that every reader uses."""
    monkeypatch.setattr("clause_tracer.ingest._hidden_items.MAX_HIDDEN_ITEMS", limit)


def _box(page: int) -> PageBox:
    return PageBox(page=page, x0=72.0, top=720.0, x1=100.0, bottom=708.0)


def test_item_count_is_findings_plus_boxes() -> None:
    without_a_box = HiddenText(span=Span(start=0, end=1), reason=HiddenReason.ZERO_WIDTH, boxes=())
    with_two_boxes = HiddenText(
        span=Span(start=2, end=3),
        reason=HiddenReason.LOW_CONTRAST,
        boxes=(_box(1), _box(2)),
    )

    assert item_count([without_a_box, with_two_boxes]) == 4


def test_items_at_the_limit_are_read(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_limit(monkeypatch, 2)

    document = read_pasted_text(TWO_HIDDEN_CHARACTERS)

    assert len(document.hidden) == 2


def test_items_over_the_limit_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_limit(monkeypatch, 1)

    with pytest.raises(InputTooLargeError) as raised:
        read_pasted_text(TWO_HIDDEN_CHARACTERS)

    assert raised.value.context == {"hidden_items": 2, "limit_hidden_items": 1}


def test_unicode_pass_stops_at_the_first_item_over(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_limit(monkeypatch, 1)

    with pytest.raises(InputTooLargeError) as raised:
        find_invisible("a\u200bb c\u200bd e\u200bf")

    assert raised.value.context["hidden_items"] == 2


def test_word_and_unicode_findings_share_one_total(monkeypatch: pytest.MonkeyPatch) -> None:
    data = build_docx(p(r("secret", hidden=True)) + p(r("a\u200bb")))

    _set_limit(monkeypatch, 2)
    document = read_word_file(data, name="a.docx")
    assert len(document.hidden) == 2

    _set_limit(monkeypatch, 1)
    with pytest.raises(InputTooLargeError) as raised:
        read_word_file(data, name="a.docx")

    assert raised.value.context["hidden_items"] == 2


def test_pdf_boxes_are_counted(monkeypatch: pytest.MonkeyPatch) -> None:
    data = mixed_ocr_scan_pages().data

    _set_limit(monkeypatch, 22)
    document = read_pdf_file(data, name="a.pdf")
    assert item_count(document.hidden) == 22

    _set_limit(monkeypatch, 21)
    with pytest.raises(InputTooLargeError) as raised:
        read_pdf_file(data, name="a.pdf")

    assert raised.value.context == {"hidden_items": 22, "limit_hidden_items": 21}


def test_pdf_stops_at_the_page_that_passes_the_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    invisible_lines = tuple(
        Text(
            x=72.0,
            baseline=720.0 - 14.0 * index,
            text=f"Invisible line {index + 1}",
            render_mode=3,
        )
        for index in range(10)
    )
    data = build_pdf(
        [
            PageSpec(items=(Text(x=72.0, baseline=720.0, text="Visible page one."),)),
            PageSpec(items=invisible_lines),
            PageSpec(items=(Text(x=72.0, baseline=720.0, text="Visible page three."),)),
        ]
    ).data
    _set_limit(monkeypatch, 21)
    seen: list[int | None] = []

    with pytest.raises(InputTooLargeError):
        read_pdf_file(data, name="a.pdf", on_page=seen.append)

    assert seen == [1, 2]
