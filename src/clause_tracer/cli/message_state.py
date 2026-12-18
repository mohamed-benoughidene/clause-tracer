"""The saved message of a review: build, regenerate, edit and the labels check (S11-M4-T6)."""

import hashlib
from collections.abc import Sequence
from datetime import datetime

from clause_tracer.core import (
    MessageState,
    ReviewId,
    ReviewStore,
    Tone,
    Wording,
    WrittenBy,
)
from clause_tracer.outputs import (
    AskItem,
    Message,
    MessageInput,
    MessageTemplates,
    build_message,
    default_ticked,
    fill_names,
    item_key,
)

SCHEMA_VERSION = 1


def labels_digest(items: Sequence[AskItem]) -> str:
    """The SHA-256 of what the message is built from: each item's key, label and wording.

    The items are taken in the order of their keys, so the order of the checklist
    does not change the digest. The ticks, the tone and the names are not part of it.
    """

    rows = sorted(
        "|".join(
            (
                item_key(item),
                item.level.value,
                item.clause_number or "",
                item.preferred_text or "",
                item.suggestion or "",
            )
        )
        for item in items
    )
    return hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()


def labels_changed(state: MessageState, items: Sequence[AskItem]) -> bool:
    """True when the labels differ from those the saved message was built from (Spec 4.7)."""

    return state.labels_digest != labels_digest(items)


def with_names(message: Message, *, to_name: str | None, from_name: str | None, tone: Tone) -> str:
    """The message text with the real names put in; the markers stay when a name is missing."""

    if to_name is None or from_name is None:
        return message.text
    return fill_names(message, to_name, from_name, tone).text


def build_message_state(
    *,
    review_id: ReviewId,
    items: Sequence[AskItem],
    ticked: frozenset[str] | None,
    tone: Tone,
    to_name: str | None,
    from_name: str | None,
    contract_name: str | None,
    templates: MessageTemplates,
    now: datetime,
) -> MessageState:
    """The message that code builds, as a state to save. Regenerate is this call again.

    Input:   the review id; every checklist item, suggestions included; the
             ticked keys (None: the default ticks); the tone; the names; the
             contract name; the templates; the time.
    Output:  a state with the text written by code and no original.
    Raises:  ValueError from `build_message` (an unknown tick, a missing entry).
    Effects: none; the caller saves the state.
    """

    chosen = default_ticked(items) if ticked is None else ticked
    message = build_message(
        MessageInput(
            items=tuple(items),
            ticked=chosen,
            tone=tone,
            to_name=to_name,
            from_name=from_name,
            contract_name=contract_name,
        ),
        templates,
    )
    text = with_names(message, to_name=to_name, from_name=from_name, tone=tone)
    return MessageState(
        review_id=review_id,
        schema_version=SCHEMA_VERSION,
        ticked=tuple(sorted(chosen)),
        tone=tone,
        to_name=to_name,
        from_name=from_name,
        text=Wording(text=text, written_by=WrittenBy.CODE),
        original=None,
        labels_digest=labels_digest(items),
        changed_at=now,
    )


def edit_message_text(state: MessageState, text: str, now: datetime) -> MessageState:
    """The state after the user typed in the message box: the text is the user's now."""

    return MessageState(
        review_id=state.review_id,
        schema_version=state.schema_version,
        ticked=state.ticked,
        tone=state.tone,
        to_name=state.to_name,
        from_name=state.from_name,
        text=Wording(text=text, written_by=WrittenBy.USER),
        original=state.original,
        labels_digest=state.labels_digest,
        changed_at=now,
    )


def regenerate_message(store: ReviewStore, state: MessageState) -> None:
    """Save a state built by `build_message_state`, which replaces the text on screen."""

    store.save_message_state(state)
