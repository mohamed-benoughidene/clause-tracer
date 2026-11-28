"""Pages whose PDF form fields hold a typed value (S5-M4-T17)."""

import io
import warnings
from collections.abc import Mapping
from typing import Any

import pikepdf
import pytest

from clause_tracer.core import EmptyInputError, InputWarning
from clause_tracer.ingest import read_pdf_file
from clause_tracer.ingest.tests.builders.pdf import PageSpec, Text, build_pdf, plain_page

TWO_PAGES = build_pdf(
    [
        PageSpec(items=(Text(x=72.0, baseline=720.0, text="Page one."),)),
        PageSpec(items=(Text(x=72.0, baseline=720.0, text="Page two."),)),
    ]
).data


def _field_page(
    widget: Mapping[str, Any],
    *,
    field: Mapping[str, Any] | None = None,
    acroform: bool = True,
    page_number: int = 1,
    base: bytes | None = None,
    empty_contents: bool = False,
) -> bytes:
    """One widget on a page, and the form field that a form lists."""
    data = plain_page(["Fees are due."]).data if base is None else base
    pdf = pikepdf.open(io.BytesIO(data))
    page = pdf.pages[page_number - 1]
    entries: dict[str, Any] = {
        "Type": pikepdf.Name("/Annot"),
        "Subtype": pikepdf.Name("/Widget"),
        "Rect": pikepdf.Array([72, 600, 272, 620]),
        "F": 4,
    }
    parent: pikepdf.Object | None = None
    if field is not None:
        parent = pdf.make_indirect(pikepdf.Dictionary(**field))
        entries["Parent"] = parent
    entries.update(widget)
    widget_ref = pdf.make_indirect(pikepdf.Dictionary(**entries))
    page.obj.Annots = pikepdf.Array([widget_ref])
    if acroform:
        listed = widget_ref if parent is None else parent
        pdf.Root.AcroForm = pikepdf.Dictionary(Fields=pikepdf.Array([listed]))
    if empty_contents:
        page.obj.Contents = pdf.make_stream(b"")
    output = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", pikepdf.PageCopyWarning)
        pdf.save(output)
    pdf.close()
    return output.getvalue()


def _assert_warns_once(data: bytes, text: str = "Fees are due.", page: int = 1) -> None:
    document = read_pdf_file(data, name="t.pdf")

    assert document.text == text
    assert document.warnings == (InputWarning(code="pdf_form_fields", page=page),)


def test_filled_text_field_warns() -> None:
    data = _field_page({"FT": pikepdf.Name("/Tx"), "V": pikepdf.String("5000")})

    _assert_warns_once(data)


def test_ticked_box_warns() -> None:
    data = _field_page(
        {
            "FT": pikepdf.Name("/Btn"),
            "V": pikepdf.Name("/Yes"),
            "AS": pikepdf.Name("/Yes"),
        }
    )

    _assert_warns_once(data)


def test_filled_choice_warns() -> None:
    data = _field_page({"FT": pikepdf.Name("/Ch"), "V": pikepdf.String("Monthly")})

    _assert_warns_once(data)


def test_value_on_the_parent_warns() -> None:
    data = _field_page(
        {},
        field={"FT": pikepdf.Name("/Tx"), "T": pikepdf.String("amount"), "V": pikepdf.String("7")},
    )

    _assert_warns_once(data)


def test_field_without_a_form_list_warns() -> None:
    data = _field_page({"FT": pikepdf.Name("/Tx"), "V": pikepdf.String("5000")}, acroform=False)

    _assert_warns_once(data)


@pytest.mark.parametrize(
    "widget",
    [
        pytest.param({"FT": pikepdf.Name("/Tx"), "V": pikepdf.String("")}, id="empty-value"),
        pytest.param({"FT": pikepdf.Name("/Tx")}, id="no-value"),
        pytest.param({"FT": pikepdf.Name("/Btn"), "V": pikepdf.Name("/Off")}, id="box-off"),
        pytest.param(
            {"FT": pikepdf.Name("/Sig"), "V": pikepdf.Dictionary(Type=pikepdf.Name("/Sig"))},
            id="signature",
        ),
    ],
)
def test_unfilled_fields_do_not_warn(widget: Mapping[str, Any]) -> None:
    document = read_pdf_file(_field_page(widget), name="t.pdf")

    assert document.warnings == ()


def test_the_page_is_named() -> None:
    data = _field_page(
        {"FT": pikepdf.Name("/Tx"), "V": pikepdf.String("5000")},
        base=TWO_PAGES,
        page_number=2,
    )

    _assert_warns_once(data, text="Page one.\nPage two.", page=2)


def test_a_page_with_only_a_filled_field_is_still_empty() -> None:
    data = _field_page(
        {"FT": pikepdf.Name("/Tx"), "V": pikepdf.String("5000")},
        base=build_pdf([PageSpec()]).data,
        empty_contents=True,
    )

    with pytest.raises(EmptyInputError):
        read_pdf_file(data, name="t.pdf")


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(b"\xfe\xff\xd8\x00\x00A", id="lone-high"),
        pytest.param(b"\xfe\xff\xdc\x00", id="lone-low"),
    ],
)
def test_broken_value_still_warns(value: bytes) -> None:
    _assert_warns_once(_field_page({"FT": pikepdf.Name("/Tx"), "V": pikepdf.String(value)}))


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(b"\xfe\xff\xd8\x00\x00A", id="lone-high"),
        pytest.param(b"\xfe\xff\xdc\x00", id="lone-low"),
    ],
)
def test_broken_value_on_the_parent_still_warns(value: bytes) -> None:
    _assert_warns_once(
        _field_page(
            {},
            field={
                "FT": pikepdf.Name("/Tx"),
                "T": pikepdf.String("amount"),
                "V": pikepdf.String(value),
            },
        )
    )
