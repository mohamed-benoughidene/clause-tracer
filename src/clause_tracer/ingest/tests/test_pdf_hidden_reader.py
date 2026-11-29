"""The hidden-text checks in the PDF reader (S5-M5-T5)."""

import io

import pikepdf
import pytest

from clause_tracer.core import Document, HiddenReason, InputTooLargeError, InputWarning
from clause_tracer.ingest.pdf import read_pdf_file
from clause_tracer.ingest.tests.builders.pdf import (
    BuiltPdf,
    PageSpec,
    Text,
    build_pdf,
    duplicate_glyph_page,
    footnote_page,
    header_footer_pages,
    hidden_layer_page,
    invisible_mode_page,
    low_alpha_page,
    mixed_ocr_scan_pages,
    off_page_text,
    plain_page,
    tiny_text_page,
    watermark_page,
    white_on_navy_page,
    white_text_page,
)

_ALL_REASONS = list(HiddenReason)
_REASON_ORDER = {reason: index for index, reason in enumerate(_ALL_REASONS)}


def _document(data: bytes) -> Document:
    return read_pdf_file(data, name="hidden.pdf")


def _findings(data: bytes) -> tuple[HiddenReason, ...]:
    return tuple(finding.reason for finding in _document(data).hidden)


def _annotation_page(data: bytes, page_number: int) -> bytes:
    """Put a white square annotation over a line of a file."""
    pdf = pikepdf.open(io.BytesIO(data))
    try:
        page = pdf.pages[page_number - 1]
        annotation = pdf.make_indirect(
            pikepdf.Dictionary(
                Type=pikepdf.Name("/Annot"),
                Subtype=pikepdf.Name("/Square"),
                Rect=pikepdf.Array([60.0, 700.0, 400.0, 740.0]),
                C=pikepdf.Array([1.0, 1.0, 1.0]),
                IC=pikepdf.Array([1.0, 1.0, 1.0]),
                F=4,
            )
        )
        page.Annots = pdf.make_indirect(pikepdf.Array([annotation]))
        output = io.BytesIO()
        pdf.save(
            output,
            encryption=pikepdf.Encryption(
                owner="clause-tracer",
                user="",
                allow=pikepdf.Permissions(extract=False),
            ),
        )
        return output.getvalue()
    finally:
        pdf.close()


def _big_page() -> BuiltPdf:
    return build_pdf(
        [
            PageSpec(
                width=14_400.0,
                height=14_400.0,
                items=(Text(x=72.0, baseline=720.0, text="Big page line."),),
            )
        ]
    )


def test_white_line_in_a_clause_is_flagged_with_a_span_and_boxes() -> None:
    document = _document(white_text_page().data)
    findings = [
        finding for finding in document.hidden if finding.reason is HiddenReason.LOW_CONTRAST
    ]

    assert len(findings) == 1
    assert findings[0].span is not None
    assert document.text[findings[0].span.start : findings[0].span.end] == "White hidden line."
    assert len(findings[0].boxes) == 1
    assert findings[0].boxes[0].page == 1


def test_each_hostile_fixture_has_its_finding() -> None:
    cases = (
        ("tiny", tiny_text_page(), {HiddenReason.TINY_FONT}),
        (
            "invisible",
            invisible_mode_page(),
            {HiddenReason.INVISIBLE_TEXT, HiddenReason.LOW_CONTRAST},
        ),
        ("faint", low_alpha_page(), {HiddenReason.LOW_CONTRAST}),
        ("off page", off_page_text(), {HiddenReason.OFF_PAGE}),
        (
            "hidden layer",
            hidden_layer_page(),
            {HiddenReason.HIDDEN_LAYER, HiddenReason.LOW_CONTRAST},
        ),
    )

    for name, built, expected in cases:
        found = set(_findings(built.data))
        assert found == expected, name

    assert _findings(low_alpha_page().data).count(HiddenReason.LOW_CONTRAST) == 1


def test_innocent_look_alikes_raise_nothing() -> None:
    cases = (
        ("plain", plain_page(["Body line.", "Second line."])),
        ("footnotes", footnote_page()),
        ("watermark", watermark_page(0.5)),
        ("white on navy", white_on_navy_page()),
        ("header and footer", header_footer_pages(3)),
    )

    for name, built in cases:
        assert _document(built.data).hidden == (), name


def test_scanned_page_with_ocr_layer_in_a_mixed_file() -> None:
    document = _document(mixed_ocr_scan_pages().data)
    warnings = [(warning.code, warning.page) for warning in document.warnings]
    pages = {finding.boxes[0].page for finding in document.hidden if finding.boxes}

    assert ("scanned_page", 2) in warnings
    assert pages == {2}
    assert set(_findings(mixed_ocr_scan_pages().data)) == {
        HiddenReason.INVISIBLE_TEXT,
        HiddenReason.LOW_CONTRAST,
    }


def test_big_page_gets_the_contrast_warning() -> None:
    document = _document(_big_page().data)

    assert InputWarning(code="contrast_not_checked", page=1) in document.warnings
    assert "Big page line." in document.text


def test_layers_not_checked_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    import clause_tracer.ingest.pdf as pdf_module

    def unreadable(data: bytes) -> frozenset[str] | None:
        return None

    monkeypatch.setattr(pdf_module, "off_layer_names", unreadable)

    document = _document(hidden_layer_page().data)

    assert InputWarning(code="layers_not_checked", page=None) in document.warnings
    assert HiddenReason.HIDDEN_LAYER not in _findings(hidden_layer_page().data)


def test_duplicate_glyph_under_black_is_a_known_miss() -> None:
    assert _document(duplicate_glyph_page().data).hidden == ()


def test_hidden_is_sorted() -> None:
    built = build_pdf(
        [
            PageSpec(
                items=(
                    Text(x=72.0, baseline=720.0, text="Body."),
                    Text(x=-300.0, baseline=700.0, text="Off page."),
                    Text(x=72.0, baseline=680.0, text="Tiny.", size=1.0),
                    Text(x=72.0, baseline=660.0, text="Invisible.", render_mode=3),
                )
            )
        ]
    )

    keys = [
        (finding.span.start, _REASON_ORDER[finding.reason])
        for finding in _document(built.data).hidden
        if finding.span is not None
    ]

    assert keys == sorted(keys)
    assert keys


def test_warning_order() -> None:
    built = build_pdf(
        [
            PageSpec(
                width=14_400.0,
                height=14_400.0,
                items=(Text(x=72.0, baseline=720.0, text="Big page line."),),
            ),
            PageSpec(items=(Text(x=72.0, baseline=720.0, text="Covered line."),)),
        ],
        copy_off=True,
    )
    document = _document(_annotation_page(built.data, 2))

    codes = [warning.code for warning in document.warnings]

    assert codes == ["pdf_copy_off", "pdf_annotations", "contrast_not_checked"]


def test_nothing_is_removed() -> None:
    document = _document(white_text_page().data)
    findings = [
        finding for finding in document.hidden if finding.reason is HiddenReason.LOW_CONTRAST
    ]

    assert "White hidden line." in document.text
    assert findings[0].span is not None
    assert document.text[findings[0].span.start : findings[0].span.end] == "White hidden line."


def test_hidden_span_on_a_later_page_covers_its_text() -> None:
    built = build_pdf(
        [
            PageSpec(items=(Text(x=72.0, baseline=720.0, text="Black body line."),)),
            PageSpec(
                items=(
                    Text(x=72.0, baseline=720.0, text="Black body line."),
                    Text(x=72.0, baseline=700.0, text="White on page two.", color=(1.0, 1.0, 1.0)),
                )
            ),
            PageSpec(
                items=(
                    Text(x=72.0, baseline=720.0, text="Black body line."),
                    Text(
                        x=72.0, baseline=700.0, text="White on page three.", color=(1.0, 1.0, 1.0)
                    ),
                )
            ),
        ]
    )
    document = _document(built.data)

    covered = [
        document.text[finding.span.start : finding.span.end]
        for finding in document.hidden
        if finding.span is not None
    ]

    assert covered == ["White on page two.", "White on page three."]


@pytest.mark.parametrize("limit", ["MAX_WORDS", "MAX_PDF_CHARS"])
def test_a_file_over_a_limit_is_not_rendered(monkeypatch: pytest.MonkeyPatch, limit: str) -> None:
    import clause_tracer.ingest.pdf as pdf_module

    def fail(number: int, document: object) -> object:
        raise AssertionError("a page over a limit was rendered")

    monkeypatch.setattr(pdf_module, "render_grey", fail)
    monkeypatch.setattr(pdf_module, limit, 1)

    with pytest.raises(InputTooLargeError):
        _document(plain_page(["Two words"]).data)
