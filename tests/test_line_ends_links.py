"""Windows line ends give the same parties, contact, clauses and links (S12D-M4-T8).

The Spec 14.5 sample is read as a file, once with "\n" and once with "\r\n"
(each "\n" of the bytes becomes "\r\n"). The finds must be the same, each span
mapped back to the "\n" text. The clause and link comparison is test f: if it
fails, the difference is reported, not corrected here.
"""

import dataclasses
from enum import Enum
from pathlib import Path
from typing import Any

from clause_tracer.core import FileKind, Span
from clause_tracer.ingest import read_text_file, split_clauses
from clause_tracer.links import map_links
from clause_tracer.privacy import find_contact, find_opening_parties

SAMPLE = (
    Path(__file__).parent.parent
    / "src"
    / "clause_tracer"
    / "ingest"
    / "samples"
    / "developer-agreement.txt"
)
NAME = "developer-agreement.txt"


def _read(data: bytes) -> tuple[Any, Any]:
    """The document and its clauses, read from the bytes."""

    document = read_text_file(data, kind=FileKind.TEXT, name=NAME)
    return document, split_clauses(document)


def _lf_map(text: str) -> list[int]:
    """For each index of a "\r\n" text, the index of the same place without "\r"."""

    mapped: list[int] = []
    kept = 0
    for character in text:
        mapped.append(kept)
        if character != "\r":
            kept += 1
    mapped.append(kept)
    return mapped


def _normal(value: object, mapping: list[int] | None) -> object:
    """A comparable form of a value: spans mapped to the "\n" text, dataclasses as tuples."""

    if isinstance(value, Span):
        if mapping is None:
            return (value.start, value.end)
        return (mapping[value.start], mapping[value.end])
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return tuple(
            (field.name, _normal(getattr(value, field.name), mapping))
            for field in dataclasses.fields(value)
        )
    if isinstance(value, (list, tuple)):
        return tuple(_normal(item, mapping) for item in value)
    if isinstance(value, Enum):
        return value.value
    return value


def _sample_bytes() -> tuple[bytes, bytes]:
    lf = SAMPLE.read_bytes()
    assert b"\r" not in lf
    return lf, lf.replace(b"\n", b"\r\n")


def test_the_sample_parties_and_contact_are_the_same_for_crlf() -> None:
    lf_bytes, crlf_bytes = _sample_bytes()
    lf_document, lf_clauses = _read(lf_bytes)
    crlf_document, crlf_clauses = _read(crlf_bytes)
    lf_terms = map_links(lf_document, lf_clauses).terms
    crlf_terms = map_links(crlf_document, crlf_clauses).terms

    lf_parties = find_opening_parties(lf_document.text, (), lf_terms)
    crlf_parties = find_opening_parties(crlf_document.text, (), crlf_terms)

    assert lf_parties, 'the sample must give its opening parties with "\\n"'
    assert crlf_parties == lf_parties
    for party in crlf_parties:
        assert "\r" not in party.name
        assert party.address is None or "\r" not in party.address
        assert "\r" not in party.role
    for party in lf_parties:
        assert find_contact(lf_document.text, (), party.name) == find_contact(
            crlf_document.text, (), party.name
        )


def test_the_sample_is_the_same_text_apart_from_its_line_ends() -> None:
    lf_bytes, crlf_bytes = _sample_bytes()
    lf_document, _ = _read(lf_bytes)
    crlf_document, _ = _read(crlf_bytes)

    assert crlf_document.text.replace("\r\n", "\n") == lf_document.text


def test_clauses_and_links_are_the_same_for_crlf() -> None:
    lf_bytes, crlf_bytes = _sample_bytes()
    lf_document, lf_clauses = _read(lf_bytes)
    crlf_document, crlf_clauses = _read(crlf_bytes)
    mapping = _lf_map(crlf_document.text)

    lf_links = map_links(lf_document, lf_clauses)
    crlf_links = map_links(crlf_document, crlf_clauses)

    assert _normal(crlf_clauses, mapping) == _normal(lf_clauses, None)
    assert _normal(crlf_links, mapping) == _normal(lf_links, None)
