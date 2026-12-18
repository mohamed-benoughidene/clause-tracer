"""The saved message state: build, edit, digest and regenerate (S11-M4-T5)."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from clause_tracer.cli.message_state import (
    build_message_state,
    edit_message_text,
    labels_changed,
    labels_digest,
    regenerate_message,
)
from clause_tracer.core import (
    InMemoryReviewStore,
    Level,
    MessageState,
    PlaybookId,
    PositionId,
    PositionType,
    PrivacyMode,
    ReviewId,
    ReviewRow,
    ReviewStatus,
    Tone,
    Wording,
    WrittenBy,
)
from clause_tracer.outputs import (
    AskItem,
    AskKind,
    MessageTemplates,
    default_ticked,
    load_message_templates,
)

TEMPLATES = Path(__file__).resolve().parents[2] / "outputs" / "templates" / "message.toml"
REVIEW_ID = ReviewId("review-1")
NOW = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
LATER = datetime(2026, 12, 18, 11, 0, tzinfo=UTC)


def _templates() -> MessageTemplates:
    return load_message_templates(TEMPLATES)


def _items() -> tuple[AskItem, ...]:
    return (
        AskItem(
            position_id=PositionId("p"),
            topic="Payment terms",
            clause_number="2.1",
            level=Level.WALK_AWAY,
            position_type=PositionType.NUMBER,
            preferred_text="30 days or less",
            kind=AskKind.LABEL,
        ),
        AskItem(
            position_id=PositionId("w"),
            topic="Liability",
            clause_number="5.4",
            level=Level.WALK_AWAY,
            position_type=PositionType.WORDS,
            preferred_text="At most the fees paid",
            kind=AskKind.LABEL,
        ),
    )


def _state(
    *,
    items: tuple[AskItem, ...] | None = None,
    ticked: frozenset[str] | None = None,
    tone: Tone = Tone.FORMAL,
    to_name: str | None = "Dana Smith",
    from_name: str | None = "Omar Ali",
) -> MessageState:
    return build_message_state(
        review_id=REVIEW_ID,
        items=items if items is not None else _items(),
        ticked=ticked,
        tone=tone,
        to_name=to_name,
        from_name=from_name,
        contract_name="development agreement",
        templates=_templates(),
        now=NOW,
    )


def test_a_built_state_is_written_by_code_with_the_default_ticks() -> None:
    state = _state()
    assert state.ticked == tuple(sorted(default_ticked(_items())))
    assert state.original is None
    assert state.text.written_by is WrittenBy.CODE


def test_names_are_put_in_when_both_are_given() -> None:
    text = _state().text.text
    assert "Dana Smith" in text
    assert "Omar Ali" in text
    assert "[TO]" not in text
    assert "[FROM]" not in text


def test_markers_stay_when_a_name_is_missing() -> None:
    text = _state(from_name=None).text.text
    assert "[TO]" in text
    assert "[FROM]" in text


def test_a_friendly_message_uses_first_names() -> None:
    friendly = _state(tone=Tone.FRIENDLY).text.text
    assert "Dana" in friendly
    assert "Dana Smith" not in friendly
    formal = _state(tone=Tone.FORMAL).text.text
    assert "Dana Smith" in formal


def test_the_digest_ignores_the_order_of_items() -> None:
    assert labels_digest(_items()) == labels_digest(tuple(reversed(_items())))


def test_the_digest_changes_with_a_label() -> None:
    items = _items()
    changed = (replace(items[0], level=Level.ACCEPTABLE), *items[1:])
    assert labels_digest(items) != labels_digest(changed)


def test_the_digest_changes_with_a_suggestion_wording() -> None:
    items = _items()
    first = replace(
        items[0], kind=AskKind.SUGGESTION, clause_id="2.1", suggestion="Payment is due."
    )
    second = replace(first, suggestion="Payment is due within 30 days.")
    assert labels_digest((first, *items[1:])) != labels_digest((second, *items[1:]))


def test_labels_changed() -> None:
    state = _state()
    assert not labels_changed(state, _items())
    items = _items()
    changed = (replace(items[0], level=Level.ACCEPTABLE), *items[1:])
    assert labels_changed(state, changed)
    other_choice = replace(state, tone=Tone.FRIENDLY, ticked=())
    assert not labels_changed(other_choice, _items())


def test_an_edit_makes_the_text_the_users() -> None:
    state = _state()
    edited = edit_message_text(state, "My own words.", LATER)
    assert edited.text == Wording(text="My own words.", written_by=WrittenBy.USER)
    assert edited.original == state.original
    assert edited.ticked == state.ticked
    assert edited.labels_digest == state.labels_digest
    assert edited.changed_at == LATER


def test_regenerate_replaces_the_saved_state() -> None:
    store = InMemoryReviewStore()
    store.create_review(
        ReviewRow(
            review_id=REVIEW_ID,
            schema_version=1,
            name="a review",
            status=ReviewStatus.DRAFT,
            playbook_id=PlaybookId("playbook-1"),
            privacy_mode=PrivacyMode.OFF,
            created_at=NOW,
            last_change=NOW,
        )
    )
    state = _state()
    store.save_message_state(state)
    store.save_message_state(edit_message_text(state, "Mine.", LATER))
    regenerate_message(store, state)
    assert store.load_message_state(REVIEW_ID) == state
    saved = store.load_message_state(REVIEW_ID)
    assert saved is not None
    assert saved.text.written_by is WrittenBy.CODE
