"""The recorded detector (S7-M4-T1)."""

import hashlib
from collections.abc import Callable

import pytest

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.cli.recorded_detector import RecordedDetector
from clause_tracer.cli.tests.detectors_for_tests import CountingDetector, FailingDetector
from clause_tracer.cli.tests.steps_for_tests import NOW, make_row
from clause_tracer.core import (
    DetectorError,
    DetectorFindings,
    FixedClock,
    InMemoryReviewStore,
    PiiDetector,
    PiiSource,
    PiiSuggestion,
    PlaceholderKind,
    RawKind,
    RawRecord,
    RecordId,
    ReviewId,
    Span,
    StorageCorruptError,
)

REVIEW = ReviewId("review-1")
NAME = "presidio-test"
TEXT = "Karim Benali signs."


def _make_store() -> InMemoryReviewStore:
    store = InMemoryReviewStore()
    store.create_review(make_row(str(REVIEW)))
    return store


def _planted(_: str) -> tuple[PiiSuggestion, ...]:
    return (
        PiiSuggestion(
            span=Span(start=0, end=12), kind=PlaceholderKind.PERSON, source=PiiSource.NER
        ),
    )


def _make_detector(
    store: InMemoryReviewStore,
    inner: PiiDetector,
    *,
    name: str = NAME,
    new_record_id: Callable[[], RecordId] | None = None,
) -> RecordedDetector:
    counter = 0

    def new_id() -> RecordId:
        nonlocal counter
        counter += 1
        return RecordId(f"raw-{counter}")

    return RecordedDetector(
        inner=inner,
        name=name,
        store=store,
        review_id=REVIEW,
        clock=FixedClock(NOW),
        new_record_id=new_record_id or new_id,
    )


def _saved(store: InMemoryReviewStore) -> tuple[RawRecord, ...]:
    return store.load_raw(REVIEW, RawKind.DETECTOR_FINDINGS)


def _decoded(record: RawRecord) -> DetectorFindings:
    return decode(record.payload, DetectorFindings, part="detector_findings")


def test_first_call_asks_the_detector_and_saves_one_record() -> None:
    store = _make_store()
    inner = CountingDetector(_planted)
    detector = _make_detector(store, inner)

    result = detector.find(TEXT)

    assert result == _planted(TEXT)
    assert inner.digests == [hashlib.sha256(TEXT.encode("utf-8")).hexdigest()]
    records = _saved(store)
    assert len(records) == 1
    assert records[0].kind is RawKind.DETECTOR_FINDINGS
    assert records[0].schema_version == 1
    assert records[0].review_id == REVIEW
    assert records[0].saved_at == NOW
    found = _decoded(records[0])
    assert found.suggestions == _planted(TEXT)


def test_same_text_again_asks_nothing() -> None:
    store = _make_store()
    inner = CountingDetector(_planted)
    detector = _make_detector(store, inner)

    first = detector.find(TEXT)
    second = detector.find(TEXT)

    assert first == second
    assert len(inner.digests) == 1
    assert len(_saved(store)) == 1


def test_other_text_asks_again_and_saves_a_second_record() -> None:
    store = _make_store()
    inner = CountingDetector(_planted)
    detector = _make_detector(store, inner)

    detector.find(TEXT)
    detector.find("Sarah Jones reports.")

    assert len(inner.digests) == 2
    assert len(_saved(store)) == 2


def test_record_holds_hash_name_and_spans_only() -> None:
    store = _make_store()
    detector = _make_detector(store, CountingDetector(_planted))

    detector.find(TEXT)

    (record,) = _saved(store)
    found = _decoded(record)
    assert found.text_sha256 == hashlib.sha256(TEXT.encode("utf-8")).hexdigest()
    assert found.detector_name == NAME
    assert b"Karim" not in record.payload


def test_error_saves_nothing_and_passes_up() -> None:
    store = _make_store()
    detector = _make_detector(store, FailingDetector())

    with pytest.raises(DetectorError):
        detector.find(TEXT)

    assert _saved(store) == ()


def test_a_second_detector_gets_zero_calls_after_a_record() -> None:
    store = _make_store()
    first = _make_detector(store, CountingDetector(_planted))
    expected = first.find(TEXT)

    second = _make_detector(store, FailingDetector(), name="other-detector")
    assert second.find(TEXT) == expected


def test_damaged_record_raises_storage_corrupt() -> None:
    store = _make_store()
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-damaged"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.DETECTOR_FINDINGS,
            payload=b"{}",
            saved_at=NOW,
        )
    )
    detector = _make_detector(store, CountingDetector(_planted))

    with pytest.raises(StorageCorruptError):
        detector.find(TEXT)
