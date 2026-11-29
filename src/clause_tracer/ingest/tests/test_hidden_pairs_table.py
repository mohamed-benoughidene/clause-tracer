"""The owner's hidden-text pairs table (S5-M5-T7, Constitution T11).

The table pairs each hostile fixture with an innocent look-alike. A hostile
row lists every finding of its fixture; an innocent row lists none. The
test reads the table and never writes to it: when a row disagrees with the
reader, the row goes to the owner.
"""

from collections.abc import Callable, Mapping
from pathlib import Path

import pytest

import clause_tracer.ingest.tests.builders.pdf as pdf_builders
import clause_tracer.ingest.tests.builders.word as word_builders
from clause_tracer.core import Document, HiddenReason, Span
from clause_tracer.core.tests.owner_tables import (
    OwnerTableError,
    as_int,
    as_str,
    load_table,
)
from clause_tracer.ingest import read_file
from clause_tracer.ingest.tests.builders.pdf import BuiltPdf

TABLE = Path(__file__).parent / "tables" / "hidden_pairs.toml"
CASE_KEYS = frozenset({"id", "pair", "kind", "builder", "args", "text", "hidden", "warnings"})
REQUIRED = frozenset({"id", "pair", "kind", "hidden", "warnings"})
HIDDEN_KEYS = frozenset({"reason", "start", "end", "boxes"})

Expectation = tuple[HiddenReason, Span | None, int]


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


def _args(value: object, where: str) -> list[object]:
    if not isinstance(value, list):
        raise OwnerTableError(f"{where}: expected a list, got {value!r}")
    return list(value)


def _built(case: Mapping[str, object]) -> bytes:
    """The file bytes of a PDF or a Word row, from its builder and args."""

    case_id = as_str(case["id"], "id")
    kind = as_str(case["kind"], f"case {case_id} kind")
    if kind not in {"pdf", "word"}:
        raise OwnerTableError(f"case {case_id}: {kind} is not a file kind")
    if "builder" not in case or "args" not in case or "text" in case:
        raise OwnerTableError(f"case {case_id}: a file row holds builder and args, not text")
    name = as_str(case["builder"], f"case {case_id} builder")
    module = pdf_builders if kind == "pdf" else word_builders
    factory: Callable[..., object] | None = getattr(module, name, None)
    if factory is None or not callable(factory):
        raise OwnerTableError(f"case {case_id}: {name} is not a builder of {kind}")
    built = factory(*_args(case["args"], f"case {case_id} args"))
    if kind == "pdf":
        if not isinstance(built, BuiltPdf):
            raise OwnerTableError(f"case {case_id}: {name} did not return a BuiltPdf")
        return built.data
    if not isinstance(built, bytes):
        raise OwnerTableError(f"case {case_id}: {name} did not return bytes")
    return built


def _document(case: Mapping[str, object]) -> Document:
    """Read a row's fixture with the reader that its kind names."""

    case_id = as_str(case["id"], "id")
    kind = as_str(case["kind"], f"case {case_id} kind")
    if kind == "text":
        if "text" not in case or "builder" in case or "args" in case:
            raise OwnerTableError(f"case {case_id}: a text row holds text, not builder and args")
        text = as_str(case["text"], f"case {case_id} text")
        return read_file(text.encode("utf-8"), name="case.txt")
    names = {"pdf": "case.pdf", "word": "case.docx"}
    return read_file(_built(case), name=names[kind])


def _hidden(value: object, where: str) -> list[Expectation]:
    """The findings of a row, in order, as reason, span and count of boxes."""

    expected: list[Expectation] = []
    for row in _rows(value, where):
        unknown = sorted(set(row) - HIDDEN_KEYS)
        if unknown:
            raise OwnerTableError(f"{where}: a finding holds an unknown key {unknown[0]}")
        reason_name = as_str(row.get("reason"), f"{where} reason")
        try:
            reason = HiddenReason(reason_name)
        except ValueError as error:
            raise OwnerTableError(f"{where}: {reason_name} is not a reason") from error
        has_start = "start" in row
        if has_start != ("end" in row):
            raise OwnerTableError(f"{where}: a span needs both start and end")
        span = (
            Span(
                start=as_int(row["start"], f"{where} start"),
                end=as_int(row["end"], f"{where} end"),
            )
            if has_start
            else None
        )
        expected.append((reason, span, as_int(row.get("boxes"), f"{where} boxes")))
    return expected


def _warnings(value: object, where: str) -> list[str]:
    return [as_str(code, f"{where} warning") for code in value] if isinstance(value, list) else []


def test_hidden_pairs_table_has_rows() -> None:
    assert _cases()


def test_every_pair_names_a_case() -> None:
    ids = {as_str(case["id"], "id") for case in _cases()}

    for case in _cases():
        pair = as_str(case["pair"], f"case {case['id']} pair")

        assert pair in ids, f"case {case['id']}: {pair} is not a case"


@pytest.mark.parametrize("case", _cases(), ids=lambda case: str(case["id"]))
def test_hidden_pairs_table(case: Mapping[str, object]) -> None:
    case_id = as_str(case["id"], "id")

    document = _document(case)

    actual = [(finding.reason, finding.span, len(finding.boxes)) for finding in document.hidden]
    assert actual == _hidden(case["hidden"], f"case {case_id} hidden")
    assert [warning.code for warning in document.warnings] == _warnings(
        case["warnings"], f"case {case_id} warnings"
    )
