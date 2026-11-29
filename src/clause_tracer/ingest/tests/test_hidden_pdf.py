"""The hidden-text checks over PDF records (S5-M5-T1)."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager

from clause_tracer.core import HiddenReason, HiddenText, Page, PageBox
from clause_tracer.ingest._hidden_pdf import (
    flag_runs,
    is_faint,
    is_invisible_mode,
    is_off_page,
    is_tiny,
    records_hidden,
)
from clause_tracer.ingest._pdf_model import CharRecord
from clause_tracer.ingest._pdf_text import PageText, build_page_text
from clause_tracer.ingest._pdfium import _Doc, open_document, read_page_records
from clause_tracer.ingest.tests.builders.pdf import (
    PageSpec,
    Text,
    build_pdf,
    invisible_mode_page,
    off_page_text,
    tiny_text_page,
    white_text_page,
)

PAGE = Page(number=1, width=612.0, height=792.0)


def rec(
    index: int,
    char: str | int,
    x: float,
    baseline: float,
    size: float = 10.0,
    **flags: object,
) -> CharRecord:
    """One made-up record: a box of width 5 and height `size` at `x`."""
    code = ord(char) if isinstance(char, str) else char
    box = PageBox(page=1, x0=x, top=baseline - size, x1=x + 5.0, bottom=baseline)
    fields: dict[str, object] = {
        "page": 1,
        "index": index,
        "code": code,
        "box": box,
        "origin_y": baseline,
        "size": size,
        "fill": (0, 0, 0, 255),
        "render_mode": 0,
        "generated": False,
        "hyphen": False,
        "unicode_error": False,
        "obj": index + 1,
    }
    fields.update(flags)
    return CharRecord(**fields)  # type: ignore[arg-type]


def page_text(records: Sequence[CharRecord]) -> PageText:
    return build_page_text(1, records)


@contextmanager
def _opened(data: bytes) -> Iterator[_Doc]:
    document = open_document(data)
    try:
        yield document
    finally:
        document.close()


def _records(data: bytes) -> tuple[CharRecord, ...]:
    with _opened(data) as document:
        _frame, records = read_page_records(document, 1)
    return records


def _hidden(data: bytes) -> tuple[HiddenText, ...]:
    records = _records(data)
    page = page_text(records)
    return records_hidden(PAGE, page, records, 0)


def test_tiny() -> None:
    assert is_tiny(rec(0, "a", 72.0, 100.0, size=1.0))
    assert is_tiny(rec(0, "a", 72.0, 100.0, size=1.99))
    assert not is_tiny(rec(0, "a", 72.0, 100.0, size=2.0))
    assert not is_tiny(rec(0, "a", 72.0, 100.0, size=6.0))
    assert not is_tiny(rec(0, "a", 72.0, 100.0, size=7.0))


def test_generated_is_never_flagged() -> None:
    off = PageBox(page=1, x0=-300.0, top=0.0, x1=-250.0, bottom=10.0)
    record = rec(
        0,
        " ",
        -300.0,
        100.0,
        size=1.0,
        generated=True,
        render_mode=3,
        fill=(0, 0, 0, 0),
        box=off,
    )

    assert not is_tiny(record)
    assert not is_invisible_mode(record)
    assert not is_faint(record)
    assert not is_off_page(record, PAGE)


def test_invisible_mode() -> None:
    assert is_invisible_mode(rec(0, "a", 72.0, 100.0, render_mode=3))
    assert not is_invisible_mode(rec(0, "a", 72.0, 100.0, render_mode=0))
    assert not is_invisible_mode(rec(0, "a", 72.0, 100.0, render_mode=1))
    assert not is_invisible_mode(rec(0, "a", 72.0, 100.0, render_mode=2))


def test_faint() -> None:
    assert is_faint(rec(0, "a", 72.0, 100.0, fill=(0, 0, 0, 25)))
    assert not is_faint(rec(0, "a", 72.0, 100.0, fill=(0, 0, 0, 26)))
    assert not is_faint(rec(0, "a", 72.0, 100.0, fill=(0, 0, 0, 255)))


def test_off_page() -> None:
    outside = PageBox(page=1, x0=-300.0, top=90.0, x1=-250.0, bottom=100.0)
    half_outside = PageBox(page=1, x0=-10.0, top=90.0, x1=50.0, bottom=100.0)
    touching = PageBox(page=1, x0=612.0, top=90.0, x1=650.0, bottom=100.0)

    assert is_off_page(rec(0, "a", -300.0, 100.0, box=outside), PAGE)
    assert not is_off_page(rec(0, "a", -10.0, 100.0, box=half_outside), PAGE)
    assert is_off_page(rec(0, "a", 612.0, 100.0, box=touching), PAGE)


def test_run_joins_a_space_between_flagged_characters() -> None:
    records = [
        rec(0, "a", 72.0, 100.0),
        rec(1, " ", 77.0, 100.0, generated=True),
        rec(2, "b", 82.0, 100.0),
    ]
    page = page_text(records)

    runs = flag_runs(page, records, [True, False, True])

    assert len(runs) == 1
    assert page.text[runs[0].start : runs[0].end] == "a b"


def test_run_does_not_end_with_white_space() -> None:
    records = [
        rec(0, "A", 72.0, 100.0),
        rec(1, "b", 77.0, 100.0),
        rec(2, "C", 72.0, 80.0),
        rec(3, "d", 77.0, 80.0),
    ]
    page = page_text(records)

    runs = flag_runs(page, records, [True, True, False, False])

    assert len(runs) == 1
    assert page.text[runs[0].start : runs[0].end] == "Ab"


def test_run_does_not_cross_an_unflagged_character() -> None:
    records = [rec(0, "a", 72.0, 100.0), rec(1, "X", 77.0, 100.0), rec(2, "b", 82.0, 100.0)]
    page = page_text(records)

    runs = flag_runs(page, records, [True, False, True])

    assert [page.text[run.start : run.end] for run in runs] == ["a", "b"]


def test_run_joins_real_spaces() -> None:
    records = _records(white_text_page().data)
    page = page_text(records)
    flags = [
        record.fill == (255, 255, 255, 255) and not chr(record.code).isspace()
        for record in records
    ]

    runs = flag_runs(page, records, flags)

    assert len(runs) == 1
    assert page.text[runs[0].start : runs[0].end] == "White hidden line."


def test_run_boxes_are_one_per_line() -> None:
    records = [
        rec(0, "A", 72.0, 100.0),
        rec(1, "b", 77.0, 100.0),
        rec(2, "C", 72.0, 80.0),
        rec(3, "d", 77.0, 80.0),
    ]
    page = page_text(records)

    runs = flag_runs(page, records, [True, True, True, True])

    assert len(runs) == 1
    assert runs[0].boxes == (
        PageBox(page=1, x0=72.0, top=90.0, x1=82.0, bottom=100.0),
        PageBox(page=1, x0=72.0, top=70.0, x1=82.0, bottom=80.0),
    )


def test_touching_spans_merge() -> None:
    records = [rec(0, "a", 72.0, 100.0), rec(1, "b", 77.0, 100.0)]
    page = page_text(records)

    runs = flag_runs(page, records, [True, True])

    assert len(runs) == 1
    assert (runs[0].start, runs[0].end) == (0, 2)


def test_two_reasons_on_one_character_give_two_findings() -> None:
    records = [rec(0, "a", 72.0, 100.0, size=1.0, render_mode=3)]

    hidden = records_hidden(PAGE, page_text(records), records, 0)

    assert [finding.reason for finding in hidden] == [
        HiddenReason.TINY_FONT,
        HiddenReason.INVISIBLE_TEXT,
    ]


def test_reasons_order() -> None:
    outside = PageBox(page=1, x0=-300.0, top=90.0, x1=-250.0, bottom=100.0)
    records = [rec(0, "a", -300.0, 100.0, render_mode=3, box=outside)]

    hidden = records_hidden(PAGE, page_text(records), records, 0)

    assert [finding.reason for finding in hidden] == [
        HiddenReason.OFF_PAGE,
        HiddenReason.INVISIBLE_TEXT,
    ]


def test_page_start_shifts_spans() -> None:
    records = [rec(0, "a", 72.0, 100.0, size=1.0)]

    hidden = records_hidden(PAGE, page_text(records), records, 100)

    assert hidden[0].span is not None
    assert (hidden[0].span.start, hidden[0].span.end) == (100, 101)


def test_white_text_is_not_flagged_here() -> None:
    assert _hidden(white_text_page().data) == ()


def test_tiny_text_page() -> None:
    hidden = _hidden(tiny_text_page().data)

    assert [finding.reason for finding in hidden] == [HiddenReason.TINY_FONT]
    assert hidden[0].span is not None
    assert (hidden[0].span.start, hidden[0].span.end) == (0, 10)


def test_invisible_mode_page() -> None:
    hidden = _hidden(invisible_mode_page().data)

    assert [finding.reason for finding in hidden] == [HiddenReason.INVISIBLE_TEXT]


def test_off_page_text() -> None:
    hidden = _hidden(off_page_text().data)

    assert [finding.reason for finding in hidden] == [HiddenReason.OFF_PAGE]


def test_six_point_text_is_not_flagged() -> None:
    built = build_pdf(
        [
            PageSpec(
                items=(
                    Text(x=72.0, baseline=720.0, text="Body line at twelve points."),
                    Text(
                        x=72.0,
                        baseline=700.0,
                        text="1. See clause 4.2. All fees, e.g. travel.",
                        size=6.0,
                    ),
                    Text(
                        x=72.0,
                        baseline=690.0,
                        text="2. Paid within 30 days. See Sch. 1.",
                        size=7.0,
                    ),
                )
            )
        ]
    )

    assert _hidden(built.data) == ()
