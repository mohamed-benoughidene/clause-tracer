"""The gate of the set runner (S10-M8-T4)."""

from datetime import UTC, datetime

from clause_tracer.adapters.storage.codec import encode
from clause_tracer.cli.set_run import _placeholder_texts
from clause_tracer.core import (
    Document,
    FileKind,
    PlaceholderEntity,
    PlaceholderKind,
    RawKind,
    RawRecord,
    RecordId,
    ReviewId,
    SourceFile,
    Span,
)

NOW = datetime(2026, 12, 16, tzinfo=UTC)
REVIEW = ReviewId("review-1")
LINE = "Mail a@example.com, Acme Ltd or 1 Market Street."


def _document() -> Document:
    return Document(
        schema_version=1,
        source=SourceFile(name="sample.txt", kind=FileKind.TEXT, sha256="0" * 64, size=len(LINE)),
        text=LINE,
        char_map=(),
        glyphs=(),
        pages=(),
        furniture=(),
        hidden=(),
        undecodable=(),
        tracked_changes=(),
        warnings=(),
    )


def _entity(kind: PlaceholderKind, number: int, name: str) -> PlaceholderEntity:
    start = LINE.index(name)
    return PlaceholderEntity(
        id=f"{kind.value}-{number}",
        kind=kind,
        number=number,
        spans=(Span(start=start, end=start + len(name)),),
    )


def _record(payload: bytes) -> RawRecord:
    return RawRecord(
        record_id=RecordId("raw-confirmed"),
        schema_version=1,
        review_id=REVIEW,
        kind=RawKind.CONFIRMED_PLACEHOLDERS,
        payload=payload,
        saved_at=NOW,
    )


def test_the_gate_counts_exact_kinds_only() -> None:
    entity_a = _entity(PlaceholderKind.EMAIL, 1, "a@example.com")
    entity_b = _entity(PlaceholderKind.COMPANY, 1, "Acme Ltd")
    entity_c = _entity(PlaceholderKind.ADDRESS, 1, "1 Market Street")
    record = _record(encode((entity_a, entity_b, entity_c)))

    assert _placeholder_texts(_document(), [record]) == ("a@example.com", "1 Market Street")


def test_the_gate_counts_nothing_without_a_record() -> None:
    assert _placeholder_texts(_document(), []) == ()
