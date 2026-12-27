"""Send and Re-run save the notes of a run only when they change (12d-M3-T1)."""

from datetime import UTC, datetime

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.cli.commands import save_why_notes, why_notes_of
from clause_tracer.cli.tests.steps_for_tests import make_row
from clause_tracer.core import (
    Level,
    Playbook,
    PlaybookId,
    Position,
    PositionId,
    PositionType,
    RawKind,
    ReviewId,
    WordsRule,
)
from clause_tracer.core.fakes import InMemoryReviewStore

NOW = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)
REVIEW = ReviewId("review-1")


def _position(position_id: str, note: str | None) -> Position:
    return Position(
        id=PositionId(position_id),
        topic="Payment terms",
        type=PositionType.WORDS,
        rule=WordsRule(
            preferred="pays in 15 days", acceptable="pays in 30 days", walk_away="pays later"
        ),
        missing_level=Level.UNSURE,
        why_note=note,
    )


def _playbook(*positions: Position) -> Playbook:
    return Playbook(
        id=PlaybookId("playbook-1"),
        schema_version=1,
        name="Test",
        side="service provider",
        customer_id=None,
        positions=positions,
        starter=False,
    )


def _store() -> InMemoryReviewStore:
    store = InMemoryReviewStore()
    store.create_review(make_row("review-1"))
    return store


def _saved(store: InMemoryReviewStore) -> list[dict[str, str]]:
    return [
        decode(record.payload, dict[str, str], part="why_notes")
        for record in store.load_raw(REVIEW, RawKind.WHY_NOTES)
    ]


def test_switch_off_gives_no_notes() -> None:
    playbook = _playbook(_position("p1", "A note"))
    assert why_notes_of(playbook, send_why_notes=False) == {}


def test_switch_on_gives_the_notes_by_position() -> None:
    playbook = _playbook(_position("p1", "A note"), _position("p2", None))
    assert why_notes_of(playbook, send_why_notes=True) == {"p1": "A note"}


def test_switch_on_saves_the_notes_once() -> None:
    store = _store()
    playbook = _playbook(_position("p1", "A note"))
    save_why_notes(store, REVIEW, playbook, send_why_notes=True, now=NOW)
    save_why_notes(store, REVIEW, playbook, send_why_notes=True, now=NOW)
    assert _saved(store) == [{"p1": "A note"}]


def test_nothing_is_saved_when_the_switch_is_off_and_nothing_was_saved() -> None:
    store = _store()
    save_why_notes(
        store, REVIEW, _playbook(_position("p1", "A note")), send_why_notes=False, now=NOW
    )
    assert _saved(store) == []


def test_a_changed_note_saves_a_new_record() -> None:
    store = _store()
    save_why_notes(
        store, REVIEW, _playbook(_position("p1", "A note")), send_why_notes=True, now=NOW
    )
    save_why_notes(
        store, REVIEW, _playbook(_position("p1", "Another note")), send_why_notes=True, now=NOW
    )
    assert _saved(store) == [{"p1": "A note"}, {"p1": "Another note"}]


def test_switch_off_after_on_saves_an_empty_map() -> None:
    store = _store()
    save_why_notes(
        store, REVIEW, _playbook(_position("p1", "A note")), send_why_notes=True, now=NOW
    )
    save_why_notes(
        store, REVIEW, _playbook(_position("p1", "A note")), send_why_notes=False, now=NOW
    )
    assert _saved(store) == [{"p1": "A note"}, {}]
