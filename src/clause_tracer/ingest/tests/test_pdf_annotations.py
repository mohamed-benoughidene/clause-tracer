"""Pages that hold a comment, a text box, a stamp or another addition (S5-M4-T19)."""

import io
import warnings
from collections.abc import Mapping, Sequence
from typing import Any

import pikepdf
import pytest

from clause_tracer.core import InputWarning
from clause_tracer.ingest import read_pdf_file
from clause_tracer.ingest.tests.builders.pdf import PageSpec, Text, build_pdf, plain_page

CAPTION = pikepdf.String("Cap is 5000")
TWO_PAGES = build_pdf(
    [
        PageSpec(items=(Text(x=72.0, baseline=720.0, text="Page one."),)),
        PageSpec(items=(Text(x=72.0, baseline=720.0, text="Page two."),)),
    ]
).data
ADDITIONS = ("/Text", "/FreeText", "/Stamp", "/Square", "/Highlight", "/StrikeOut")


def _appearance(pdf: pikepdf.Pdf) -> pikepdf.Object:
    stream = pdf.make_stream(b"")
    stream.Type = pikepdf.Name("/XObject")
    stream.Subtype = pikepdf.Name("/Form")
    stream.BBox = pikepdf.Array([0, 0, 200, 20])
    return pdf.make_indirect(stream)


def _with_annotations(
    annotations: Sequence[Mapping[str, Any]],
    *,
    page_number: int = 1,
    base: bytes | None = None,
) -> bytes:
    """The given annotations on one page of a text file, then the bytes."""
    data = plain_page(["Fees are due."]).data if base is None else base
    pdf = pikepdf.open(io.BytesIO(data))
    page = pdf.pages[page_number - 1]
    made: list[pikepdf.Object] = []
    for annotation in annotations:
        entries: dict[str, Any] = {
            "Type": pikepdf.Name("/Annot"),
            "Rect": pikepdf.Array([72, 600, 272, 620]),
            "F": 4,
        }
        entries.update(annotation)
        if entries.pop("appearance", False):
            entries["AP"] = pikepdf.Dictionary(N=_appearance(pdf))
        made.append(pdf.make_indirect(pikepdf.Dictionary(**entries)))
    page.obj.Annots = pikepdf.Array(made)
    output = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", pikepdf.PageCopyWarning)
        pdf.save(output)
    pdf.close()
    return output.getvalue()


@pytest.mark.parametrize("subtype", ADDITIONS)
@pytest.mark.parametrize("appearance", [False, True], ids=["no-ap", "with-ap"])
def test_an_addition_warns(subtype: str, appearance: bool) -> None:
    data = _with_annotations(
        [{"Subtype": pikepdf.Name(subtype), "Contents": CAPTION, "appearance": appearance}]
    )

    document = read_pdf_file(data, name="t.pdf")

    assert document.text == "Fees are due."
    assert document.warnings == (InputWarning(code="pdf_annotations", page=1),)


def test_links_and_popups_do_not_warn() -> None:
    link = _with_annotations([{"Subtype": pikepdf.Name("/Link")}])
    popup = _with_annotations([{"Subtype": pikepdf.Name("/Popup")}])
    widget = _with_annotations([{"Subtype": pikepdf.Name("/Widget"), "FT": pikepdf.Name("/Tx")}])

    assert read_pdf_file(link, name="t.pdf").warnings == ()
    assert read_pdf_file(popup, name="t.pdf").warnings == ()
    assert read_pdf_file(widget, name="t.pdf").warnings == ()


def test_the_page_is_named_once() -> None:
    data = _with_annotations(
        [{"Subtype": pikepdf.Name("/Text")}, {"Subtype": pikepdf.Name("/Text")}],
        base=TWO_PAGES,
        page_number=2,
    )

    document = read_pdf_file(data, name="t.pdf")

    assert document.text == "Page one.\nPage two."
    assert document.warnings == (InputWarning(code="pdf_annotations", page=2),)


def test_fields_come_before_additions() -> None:
    data = _with_annotations(
        [
            {
                "Subtype": pikepdf.Name("/Widget"),
                "FT": pikepdf.Name("/Tx"),
                "V": pikepdf.String("7"),
            },
            {"Subtype": pikepdf.Name("/Text"), "Contents": CAPTION},
        ]
    )

    document = read_pdf_file(data, name="t.pdf")

    assert [warning.code for warning in document.warnings] == [
        "pdf_form_fields",
        "pdf_annotations",
    ]
