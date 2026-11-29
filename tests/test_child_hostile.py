"""Hostile files end as named input errors in a real child (S5-M2-T7)."""

import io
import subprocess
import sys
from functools import cache
from typing import Any, Literal

import pikepdf
import pytest

from clause_tracer.cli.child_runner import ChildLimits, read_file_in_child
from clause_tracer.core import (
    EncryptedPdfError,
    InputTooLargeError,
    InputWarning,
    OldWordFileError,
    ScannedPdfError,
    UnreadableFileError,
)
from clause_tracer.ingest import read_file
from clause_tracer.ingest.limits import MAX_PDF_PAGES, MAX_XML_PART_BYTES, MAX_ZIP_MEMBERS
from clause_tracer.ingest.tests.builders.hostile import (
    big_xml_docx,
    deep_xml_docx,
    doctype_docx,
    entity_docx,
    huge_text_node_docx,
    lying_low_docx,
    many_members_docx,
    not_a_zip,
    ole2_bytes,
    pdf_dense_text,
    pdf_image_bomb,
    pdf_many_pages,
    zip_bomb_docx,
)
from clause_tracer.ingest.tests.builders.pdf import (
    PageSpec,
    Text,
    build_pdf,
    plain_page,
    scanned_page,
)

_MIB = 1024 * 1024


def _reason(error: UnreadableFileError) -> object:
    return error.context["reason"]


@cache
def _bomb_after_text() -> bytes:
    """A text page followed by the page of a 24,000-pixel image bomb."""
    bomb = pikepdf.open(io.BytesIO(pdf_image_bomb(24_000, 24_000)))
    text = pikepdf.open(io.BytesIO(plain_page(["Text page one."]).data))
    try:
        bomb.pages.insert(0, text.pages[0])
        output = io.BytesIO()
        bomb.save(output)
        return output.getvalue()
    finally:
        bomb.close()
        text.close()


def _big_part() -> bytes:
    return big_xml_docx(MAX_XML_PART_BYTES - _MIB)


def test_ole2_is_old_word() -> None:
    with pytest.raises(OldWordFileError):
        read_file_in_child(ole2_bytes(), name="a.doc")


def test_not_a_zip() -> None:
    with pytest.raises(UnreadableFileError) as raised:
        read_file_in_child(not_a_zip(), name="a.docx")

    assert _reason(raised.value) == "zip_invalid"


def test_too_many_members() -> None:
    with pytest.raises(UnreadableFileError) as raised:
        read_file_in_child(many_members_docx(MAX_ZIP_MEMBERS + 1), name="a.docx")

    assert _reason(raised.value) == "too_many_members"


def test_zip_bomb_is_input_too_large() -> None:
    with pytest.raises(InputTooLargeError):
        read_file_in_child(zip_bomb_docx(100 * _MIB), name="a.docx")


def test_lying_low() -> None:
    with pytest.raises(UnreadableFileError):
        read_file_in_child(lying_low_docx(), name="a.docx")


def test_doctype() -> None:
    with pytest.raises(UnreadableFileError) as raised:
        read_file_in_child(doctype_docx(), name="a.docx")

    assert _reason(raised.value) == "doctype"


@pytest.mark.parametrize("kind", ["internal", "external_file", "external_url", "parameter"])
def test_each_entity_kind(
    kind: Literal["internal", "external_file", "external_url", "parameter"],
) -> None:
    with pytest.raises(UnreadableFileError) as raised:
        read_file_in_child(entity_docx(kind), name="a.docx")

    assert _reason(raised.value) == "doctype"


def test_deep_xml() -> None:
    with pytest.raises(UnreadableFileError) as raised:
        read_file_in_child(deep_xml_docx(255), name="a.docx")

    assert _reason(raised.value) == "xml_invalid"


def test_huge_text_node() -> None:
    with pytest.raises(UnreadableFileError) as raised:
        read_file_in_child(huge_text_node_docx(11 * _MIB), name="a.docx")

    assert _reason(raised.value) == "xml_invalid"


def test_too_slow() -> None:
    with pytest.raises(UnreadableFileError) as raised:
        read_file_in_child(_big_part(), name="a.docx", limits=ChildLimits(timeout_s=0.4))

    assert _reason(raised.value) == "too_slow"


@pytest.mark.skipif(
    sys.platform == "win32", reason="committed memory differs: S5-M6-T6 tests Windows"
)
def test_too_greedy() -> None:
    with pytest.raises(UnreadableFileError) as raised:
        read_file_in_child(_big_part(), name="a.docx", limits=ChildLimits(memory_bytes=600 * _MIB))

    assert _reason(raised.value) == "memory"


def test_no_child_left_running(monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[subprocess.Popen[Any]] = []
    real_popen = subprocess.Popen

    def keep(*args: Any, **kwargs: Any) -> subprocess.Popen[Any]:
        process = real_popen(*args, **kwargs)
        started.append(process)
        return process

    monkeypatch.setattr(subprocess, "Popen", keep)

    with pytest.raises(UnreadableFileError) as raised:
        read_file_in_child(_big_part(), name="a.docx", limits=ChildLimits(timeout_s=0.4))

    assert _reason(raised.value) == "too_slow"
    assert started
    assert started[0].poll() is not None


def test_too_many_pages() -> None:
    with pytest.raises(InputTooLargeError) as raised:
        read_file_in_child(pdf_many_pages(MAX_PDF_PAGES + 1), name="a.pdf")

    assert raised.value.context["pages"] == MAX_PDF_PAGES + 1


def test_dense_pdf_stops_at_the_word_limit() -> None:
    data = pdf_dense_text(pages=2, chars_per_page=60_000, word_length=1)

    with pytest.raises(InputTooLargeError) as raised:
        read_file_in_child(data, name="a.pdf")

    assert raised.value.context["limit_words"] == 50_000


def test_slow_page_is_named() -> None:
    data = pdf_dense_text(pages=1, chars_per_page=100_000)

    with pytest.raises(UnreadableFileError) as raised:
        read_file_in_child(data, name="a.pdf", limits=ChildLimits(page_budget_s=0.3))

    assert _reason(raised.value) == "page_too_slow"
    assert raised.value.context["page"] == 1


def test_pdf_over_the_character_limit_through_the_child() -> None:
    data = pdf_dense_text(pages=17, chars_per_page=25_000)

    with pytest.raises(InputTooLargeError) as raised:
        read_file_in_child(data, name="a.pdf", limits=ChildLimits(timeout_s=180.0))

    assert raised.value.context["limit_chars"] == 400_000


def test_pdf_too_slow_overall() -> None:
    data = pdf_dense_text(pages=400, chars_per_page=2_000)

    limits = ChildLimits(timeout_s=1.0, page_budget_s=60.0)

    with pytest.raises(UnreadableFileError) as raised:
        read_file_in_child(data, name="a.pdf", limits=limits)

    assert _reason(raised.value) == "too_slow"


def test_encrypted_pdf_through_the_child() -> None:
    data = build_pdf([PageSpec()], user_password="x").data

    with pytest.raises(EncryptedPdfError):
        read_file_in_child(data, name="a.pdf")


def test_scanned_pdf_through_the_child() -> None:
    with pytest.raises(ScannedPdfError):
        read_file_in_child(scanned_page().data, name="a.pdf")


def test_clean_pdf_round_trips() -> None:
    data = plain_page(["Hello world."]).data

    assert read_file_in_child(data, name="a.pdf") == read_file(data, name="a.pdf")


def test_garbage_pdf() -> None:
    with pytest.raises(UnreadableFileError) as raised:
        read_file_in_child(b"%PDF-1.7 garbage", name="a.pdf")

    assert _reason(raised.value) == "pdf_invalid"


def test_damaged_page_through_the_child() -> None:
    data = plain_page(["Hello"]).data.replace(b"/Count 1", b"/Count 5")

    with pytest.raises(UnreadableFileError) as raised:
        read_file_in_child(data, name="a.pdf")

    assert _reason(raised.value) == "pdf_invalid"


def test_image_bomb_page_is_read_with_the_default_limits() -> None:
    data = pdf_image_bomb(20_000, 20_000)

    with pytest.raises(ScannedPdfError):
        read_file_in_child(data, name="a.pdf", limits=ChildLimits(timeout_s=15.0))


@pytest.mark.timing
def test_image_bomb_is_named_by_the_page_budget() -> None:
    with pytest.raises(UnreadableFileError) as raised:
        read_file_in_child(_bomb_after_text(), name="a.pdf", limits=ChildLimits(page_budget_s=0.2))

    assert _reason(raised.value) == "page_too_slow"
    assert raised.value.context["page"] == 2


def test_image_bomb_pages_run_out_of_time() -> None:
    data = pdf_image_bomb(20_000, 20_000, pages=1000)
    limits = ChildLimits(timeout_s=8.0, page_budget_s=60.0)

    with pytest.raises(UnreadableFileError) as raised:
        read_file_in_child(data, name="a.pdf", limits=limits)

    assert _reason(raised.value) == "too_slow"


@pytest.mark.skipif(
    sys.platform == "win32", reason="committed memory differs: S5-M6-T6 tests Windows"
)
def test_image_bomb_is_read_at_400_mib() -> None:
    document = read_file_in_child(
        _bomb_after_text(), name="a.pdf", limits=ChildLimits(memory_bytes=400 * _MIB)
    )

    assert InputWarning(code="scanned_page", page=2) in document.warnings


def test_huge_page_is_not_rendered() -> None:
    data = build_pdf(
        [
            PageSpec(
                width=14_400.0,
                height=14_400.0,
                items=(Text(x=72.0, baseline=720.0, text="Big page line."),),
            )
        ]
    ).data

    document = read_file_in_child(data, name="a.pdf", limits=ChildLimits(timeout_s=15.0))

    assert InputWarning(code="contrast_not_checked", page=1) in document.warnings
    assert "Big page line." in document.text


_HIDDEN_TEXT_LINE = ("a\u200b" * 1_000) + "a\n"


def test_too_many_hidden_items_through_the_child() -> None:
    data = (_HIDDEN_TEXT_LINE * 60).encode("utf-8")

    with pytest.raises(InputTooLargeError) as raised:
        read_file_in_child(data, name="a.txt")

    assert raised.value.context == {"hidden_items": 50_001, "limit_hidden_items": 50_000}


def test_a_million_hidden_items_is_refused_by_name() -> None:
    data = (_HIDDEN_TEXT_LINE * 1_000).encode("utf-8")

    with pytest.raises(InputTooLargeError) as raised:
        read_file_in_child(data, name="a.txt")

    assert raised.value.context["limit_hidden_items"] == 50_000
