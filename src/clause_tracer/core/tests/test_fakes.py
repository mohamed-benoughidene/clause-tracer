"""The detector, secret store and clock fakes (S1-M4-T4)."""

from datetime import UTC, datetime, timedelta

import pytest

from clause_tracer.core import (
    Clock,
    FixedClock,
    InMemoryReviewStore,
    InMemorySecretStore,
    PiiDetector,
    ReviewId,
    ReviewStore,
    SecretStore,
)
from clause_tracer.core.enums import PiiSource, PlaceholderKind
from clause_tracer.core.fakes import FakePiiDetector
from clause_tracer.core.placeholders import PiiSuggestion
from clause_tracer.core.tests.shapes_for_tests import (
    make_message_state,
    make_review_row,
    make_suggestion,
)
from clause_tracer.core.wording import Span

NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC)


def _suggestion() -> PiiSuggestion:
    return PiiSuggestion(
        span=Span(start=5, end=9),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )


def test_detector_returns_planted_suggestions() -> None:
    planted = _suggestion()
    detector = FakePiiDetector({"John Smith signs here.": (planted,)})
    assert detector.find("John Smith signs here.") == (planted,)


def test_detector_returns_nothing_for_other_text() -> None:
    detector = FakePiiDetector({"John Smith signs here.": (_suggestion(),)})
    assert detector.find("Nothing planted here.") == ()


def test_clock_returns_its_time() -> None:
    clock = FixedClock(NOW)
    assert clock.now() == NOW


def test_clock_moves_forward_and_back() -> None:
    clock = FixedClock(NOW)
    clock.advance(timedelta(days=3))
    assert clock.now() == datetime(2026, 11, 19, 9, 0, 0, tzinfo=UTC)
    clock.advance(timedelta(hours=-6))
    assert clock.now() == datetime(2026, 11, 19, 3, 0, 0, tzinfo=UTC)
    clock.set(NOW)
    assert clock.now() == NOW


def test_clock_rejects_naive_datetime() -> None:
    naive = datetime(2026, 11, 16, 9, 0, 0)
    with pytest.raises(ValueError, match="datetime must be timezone-aware"):
        FixedClock(naive)
    clock = FixedClock(NOW)
    with pytest.raises(ValueError, match="datetime must be timezone-aware"):
        clock.set(naive)


def test_fakes_satisfy_their_ports() -> None:
    # mypy strict checks these assignments against the ports.
    detector: PiiDetector = FakePiiDetector({})
    secrets: SecretStore = InMemorySecretStore()
    clock: Clock = FixedClock(NOW)
    review_store: ReviewStore = InMemoryReviewStore()
    assert detector is not None
    assert secrets is not None
    assert clock is not None
    assert review_store is not None


def _store_with_a_review() -> InMemoryReviewStore:
    store = InMemoryReviewStore()
    store.create_review(make_review_row("r1", NOW))
    return store


def test_fake_suggestion_round_trip() -> None:
    store = _store_with_a_review()
    suggestion = make_suggestion("r1", "c1", NOW)
    store.save_suggestion(suggestion)
    assert store.load_suggestions(ReviewId("r1")) == (suggestion,)


def test_fake_message_state_round_trip() -> None:
    store = _store_with_a_review()
    state = make_message_state("r1", NOW)
    store.save_message_state(state)
    assert store.load_message_state(ReviewId("r1")) == state


def test_fake_delete_review_removes_suggestions_and_message() -> None:
    store = _store_with_a_review()
    store.save_suggestion(make_suggestion("r1", "c1", NOW))
    store.save_message_state(make_message_state("r1", NOW))
    store.delete_review(ReviewId("r1"))
    assert store.load_suggestions(ReviewId("r1")) == ()
    assert store.load_message_state(ReviewId("r1")) is None
