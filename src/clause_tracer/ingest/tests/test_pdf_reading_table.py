"""The owner's PDF reading table (S5-M4-T12, Constitution T11)."""

from collections.abc import Callable, Mapping
from pathlib import Path

import pytest

import clause_tracer.ingest.tests.builders.pdf as builders
from clause_tracer.core import InputError, InputWarning, Page, Span
from clause_tracer.core.tests.owner_tables import (
    OwnerTableError,
    as_int,
    as_str,
    load_table,
)
from clause_tracer.ingest import read_pdf_file
from clause_tracer.ingest.tests.builders.pdf import BuiltPdf

TABLE = Path(__file__).parent / "tables" / "pdf_reading.toml"
CASE_KEYS = frozenset(
    {
        "id",
        "builder",
        "args",
        "text",
        "furniture",
        "undecodable",
        "warnings",
        "pages",
        "error",
        "details",
    }
)
REQUIRED = frozenset({"id", "builder", "args"})
READING_KEYS = frozenset({"text", "furniture", "undecodable", "warnings", "pages"})
ERROR_KEYS = frozenset({"id", "builder", "args", "error", "details"})


def _cases() -> tuple[Mapping[str, object], ...]:
    return load_table(TABLE, case_keys=CASE_KEYS, required=REQUIRED).cases


def _rows(value: object, where: str) -> tuple[Mapping[str, object], ...]:
    if not isinstance(value, list):
        raise OwnerTableError(f"{where}: expected a list, got {value!r}")
    rows: list[Mapping[str, object]] = []
    for row in value:
        if not isinstance(row, dict):
            raise OwnerTableError(f"{where}: expected a table, got {row!r}")
        rows.append(row)
    return tuple(rows)


def _number(value: object, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise OwnerTableError(f"{where}: expected a number, got {value!r}")
    return float(value)


def _spans(value: object, where: str) -> tuple[Span, ...]:
    return tuple(
        Span(start=as_int(row["start"], where), end=as_int(row["end"], where))
        for row in _rows(value, where)
    )


def _warnings(value: object, where: str) -> tuple[InputWarning, ...]:
    return tuple(
        InputWarning(
            code=as_str(row["code"], where),
            page=None if "page" not in row else as_int(row["page"], where),
        )
        for row in _rows(value, where)
    )


def _pages(value: object, where: str) -> tuple[Page, ...]:
    return tuple(
        Page(
            number=as_int(row["number"], where),
            width=_number(row["width"], where),
            height=_number(row["height"], where),
        )
        for row in _rows(value, where)
    )


def _args(value: object, where: str) -> list[object]:
    if not isinstance(value, list):
        raise OwnerTableError(f"{where}: expected a list, got {value!r}")
    return list(value)


def _builder(case: Mapping[str, object]) -> BuiltPdf:
    name = as_str(case["builder"], "builder")
    factory: Callable[..., BuiltPdf] | None = getattr(builders, name, None)
    if factory is None or not callable(factory):
        raise OwnerTableError(f"builder: {name} is not a function of builders/pdf.py")
    built = factory(*_args(case["args"], "args"))
    if not isinstance(built, BuiltPdf):
        raise OwnerTableError(f"builder: {name} did not return a BuiltPdf")
    return built


def _details(value: object, where: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise OwnerTableError(f"{where}: expected a table, got {value!r}")
    return dict(value)


def test_pdf_reading_table_has_rows() -> None:
    assert _cases()


@pytest.mark.parametrize("case", _cases(), ids=lambda case: str(case["id"]))
def test_pdf_reading_table(case: Mapping[str, object]) -> None:
    data = _builder(case).data

    if "error" in case:
        assert set(case) == ERROR_KEYS, f"case {case['id']}: an error row holds other keys"
        with pytest.raises(InputError) as raised:
            read_pdf_file(data, name="t.pdf")

        assert raised.value.code == as_str(case["error"], "error")
        assert dict(raised.value.context) == _details(case["details"], "details")
        return

    assert set(case) == READING_KEYS | REQUIRED, f"case {case['id']}: a reading row misses a key"

    document = read_pdf_file(data, name="t.pdf")

    assert document.text == as_str(case["text"], "text")
    assert document.furniture == _spans(case["furniture"], "furniture")
    assert document.undecodable == _spans(case["undecodable"], "undecodable")
    assert document.warnings == _warnings(case["warnings"], "warnings")
    assert document.pages == _pages(case["pages"], "pages")
