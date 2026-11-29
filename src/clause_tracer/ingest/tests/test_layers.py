"""Text in an optional-content layer that is switched off (S5-M5-T3)."""

import io
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import pikepdf
import pytest

from clause_tracer.core import Document, HiddenReason
from clause_tracer.ingest._layers import off_layer_names
from clause_tracer.ingest._pdf_model import CharRecord
from clause_tracer.ingest._pdfium import _Doc, open_document, read_page_records
from clause_tracer.ingest.pdf import read_pdf_file
from clause_tracer.ingest.tests.builders.pdf import (
    BuiltPdf,
    Layer,
    PageSpec,
    Text,
    build_pdf,
    hidden_layer_page,
    plain_page,
)


def _rewrite(data: bytes, change: Callable[[pikepdf.Pdf], None]) -> bytes:
    """Open a file, let `change` edit it, and return its bytes."""
    pdf = pikepdf.open(io.BytesIO(data))
    try:
        change(pdf)
        output = io.BytesIO()
        pdf.save(output)
        return output.getvalue()
    finally:
        pdf.close()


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


def _layers(data: bytes) -> set[tuple[str, ...]]:
    return {record.layers for record in _records(data)}


def _document(data: bytes) -> Document:
    return read_pdf_file(data, name="layers.pdf")


def _reasons(document: Document) -> list[HiddenReason]:
    return [finding.reason for finding in document.hidden]


def _visible_layer_page() -> BuiltPdf:
    return build_pdf(
        [
            PageSpec(
                items=(Text(x=72.0, baseline=720.0, text="Body line."),),
                layers=(
                    Layer(
                        name="Visible",
                        items=(Text(x=72.0, baseline=700.0, text="Visible layer."),),
                        visible=True,
                    ),
                ),
            )
        ]
    )


def test_marks_give_the_layer_name() -> None:
    records = _records(hidden_layer_page().data)
    layer_names = [record.layers for record in records]

    assert ("Hidden",) in layer_names
    assert ("Visible",) in layer_names
    assert () in layer_names
    hidden = [record for record in records if record.layers == ("Hidden",)]
    assert "".join(chr(record.code) for record in hidden) == "Hidden layer."


def test_off_names() -> None:
    assert off_layer_names(hidden_layer_page().data) == frozenset({"Hidden"})


_LAYER_NAMES: tuple[pikepdf.String, ...] = (
    pikepdf.String(b"\xfe\xff" + "Hidden".encode("utf-16-be")),
    pikepdf.String("Entwürfe"),
    pikepdf.String("隠し"),
    pikepdf.String(b"\xef\xbb\xbfHidden"),
)


@pytest.mark.parametrize("name", _LAYER_NAMES, ids=["utf-16", "accented", "japanese", "utf-8-bom"])
def test_layer_name_in_any_encoding_is_matched(name: pikepdf.String) -> None:
    def rename(pdf: pikepdf.Pdf) -> None:
        for group in pdf.Root.OCProperties.OCGs:
            if str(group.Name) == "Hidden":
                group.Name = name

    document = _document(_rewrite(hidden_layer_page().data, rename))
    findings = [
        finding for finding in document.hidden if finding.reason is HiddenReason.HIDDEN_LAYER
    ]

    assert len(findings) == 1
    assert findings[0].span is not None
    assert document.text[findings[0].span.start : findings[0].span.end] == "Hidden layer."


def test_base_state_off() -> None:
    def base_state_off(pdf: pikepdf.Pdf) -> None:
        properties = pdf.Root.OCProperties
        visible = next(group for group in properties.OCGs if str(group.Name) == "Visible")
        properties.D.BaseState = pikepdf.Name("/OFF")
        properties.D.ON = pikepdf.Array([visible])

    data = _rewrite(hidden_layer_page().data, base_state_off)

    assert off_layer_names(data) == frozenset({"Hidden"})


def test_no_properties_gives_empty_set() -> None:
    assert off_layer_names(plain_page(["Hello"]).data) == frozenset()


def test_pikepdf_failure_gives_none() -> None:
    assert off_layer_names(b"not a PDF file") is None


def test_layer_text_is_in_the_text_and_has_a_span() -> None:
    document = _document(hidden_layer_page().data)
    findings = [
        finding for finding in document.hidden if finding.reason is HiddenReason.HIDDEN_LAYER
    ]

    assert document.text.count("Hidden layer.") == 1
    assert len(findings) == 1
    assert findings[0].span is not None
    assert document.text[findings[0].span.start : findings[0].span.end] == "Hidden layer."
    assert len(findings[0].boxes) == 1
    assert findings[0].boxes[0].page == 1


def test_visible_layer_is_not_flagged() -> None:
    document = _document(_visible_layer_page().data)

    assert HiddenReason.HIDDEN_LAYER not in _reasons(document)


def test_duplicate_names_count_as_off() -> None:
    def duplicate(pdf: pikepdf.Pdf) -> None:
        properties = pdf.Root.OCProperties
        properties.OCGs.append(
            pdf.make_indirect(
                pikepdf.Dictionary(
                    Type=pikepdf.Name("/OCG"),
                    Name=pikepdf.String("Hidden"),
                )
            )
        )

    data = _rewrite(hidden_layer_page().data, duplicate)

    assert off_layer_names(data) == frozenset({"Hidden"})


def test_pikepdf_is_not_called_without_a_layer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import clause_tracer.ingest.pdf as pdf_module

    def fail(data: bytes) -> frozenset[str] | None:
        raise AssertionError("pikepdf was called for a file with no layer")

    monkeypatch.setattr(pdf_module, "off_layer_names", fail)

    document = _document(plain_page(["Hello"]).data)

    assert document.hidden == ()


def test_layer_without_a_name_is_a_known_limit() -> None:
    def no_names(pdf: pikepdf.Pdf) -> None:
        for group in pdf.Root.OCProperties.OCGs:
            del group["/Name"]

    data = _rewrite(hidden_layer_page().data, no_names)

    assert off_layer_names(data) == frozenset()
    assert HiddenReason.HIDDEN_LAYER not in _reasons(_document(data))


def test_ocmd_is_a_known_limit() -> None:
    def ocmd(pdf: pikepdf.Pdf) -> None:
        page = pdf.pages[0]
        properties = page.obj.Resources.Properties
        group = properties["/Hidden"]
        properties["/MC0"] = pdf.make_indirect(
            pikepdf.Dictionary(Type=pikepdf.Name("/OCMD"), OCGs=pikepdf.Array([group]))
        )
        page.contents_coalesce()
        content = page.obj.Contents.read_bytes()
        page.obj.Contents = pdf.make_stream(content.replace(b"/OC /Hidden BDC", b"/OC /MC0 BDC"))

    data = _rewrite(hidden_layer_page().data, ocmd)

    assert HiddenReason.HIDDEN_LAYER not in _reasons(_document(data))
