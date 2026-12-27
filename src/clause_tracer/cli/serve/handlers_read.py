"""The read handlers: list reviews, read one, and put names back (S12A-M3-T4).

Input:   the context of the request and its params.
Output:  one result object for each handler.
Effects: `get_review` of a Draft runs the Draft steps when a saved change is
         newer than the privacy list. It sends no AI record, no raw payload other than the
         playbook snapshot, no cost and no file bytes.
"""

import json
from collections.abc import Mapping
from datetime import datetime

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.cli.serve.handlers_draft import finish_saved_changes
from clause_tracer.cli.serve.params import need_review_id
from clause_tracer.cli.serve.session import Context
from clause_tracer.cli.serve.wire import FRAMING_BAD_PARAMS, Fault
from clause_tracer.core import (
    Clause,
    ClauseFix,
    Document,
    Party,
    PlaceholderEntity,
    Playbook,
    PrivacyCorrection,
    RawKind,
    ReviewId,
    ReviewNotFoundError,
    ReviewRow,
    ReviewStatus,
    ReviewStore,
    apply_auto_delete_setting,
    canonical_json_bytes,
    days_in_force,
    due_at,
    fixes_in_force,
)
from clause_tracer.ingest import find_cut_boxes
from clause_tracer.privacy import anonymise, kept_rows, restore_reply

STEP_NAMES: tuple[str, ...] = (
    "read",
    "split",
    "links",
    "find",
    "group",
    "anonymise",
    "sent_text",
    "match",
    "extract",
    "judge",
    "text",
    "types",
)
# The steps whose output a page reads, each with the fields that no page reads. These fields grow
# with every letter of the contract, so a long file would not fit in one message.
_UNREAD_FIELDS: Mapping[str, frozenset[str]] = {
    "read": frozenset({"glyphs", "char_map"}),
    "split": frozenset({"sentences"}),
    "group": frozenset(),
}
_MAX_TEXTS = 200
_MAX_TEXT = 100_000


def _to_json(value: object) -> object:
    """One shape as its JSON value."""

    return json.loads(canonical_json_bytes(value))


def _entry(row: ReviewRow, days: int) -> dict[str, object]:
    running = row.status is ReviewStatus.RUNNING
    return {
        "review_id": str(row.review_id),
        "name": row.name,
        "status": row.status.value,
        "playbook_id": str(row.playbook_id),
        "privacy_mode": row.privacy_mode.value,
        "created_at": row.created_at.isoformat(),
        "last_change": row.last_change.isoformat(),
        "auto_delete_at": None if running else due_at(row.last_change, days).isoformat(),
    }


def list_reviews(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Every review, newest change first, as a short entry."""

    store = context.engine.store
    now: datetime = context.env.clock.now()
    days = days_in_force(
        apply_auto_delete_setting(
            store.load_auto_delete_policy(), context.engine.settings.auto_delete_days, now
        ),
        now,
    )
    rows = [row for row in map(store.load_review, store.list_reviews()) if row is not None]
    rows.sort(key=lambda row: str(row.review_id))
    rows.sort(key=lambda row: row.last_change, reverse=True)
    return {"reviews": [_entry(row, days) for row in rows]}


def _for_pages(step: str, output: bytes) -> object:
    """The output of one step as the pages need it: `{}` when they only ask if it is finished."""

    if step not in _UNREAD_FIELDS:
        return {}
    unread = _UNREAD_FIELDS[step]
    shape = json.loads(output)
    if isinstance(shape, list):
        return [{key: one[key] for key in one if key not in unread} for one in shape]
    return {key: shape[key] for key in shape if key not in unread}


def get_review(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """One review's stored data, in placeholder form, with the step outputs that a page reads."""

    review_id = need_review_id(params)
    store = context.engine.store
    row = store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    finish_saved_changes(context.env, context.engine, row)
    now: datetime = context.env.clock.now()
    days = days_in_force(
        apply_auto_delete_setting(
            store.load_auto_delete_policy(), context.engine.settings.auto_delete_days, now
        ),
        now,
    )
    derived: dict[str, object] = {}
    for step in STEP_NAMES:
        record = store.load_latest_derived(review_id, step)
        if record is not None:
            derived[step] = _for_pages(step, record.output)
    message_state = store.load_message_state(review_id)
    not_covered = store.load_not_covered_read(review_id)
    snapshots = store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)
    snapshot = (
        _to_json(decode(snapshots[-1].payload, Playbook, part="playbook_snapshot"))
        if snapshots
        else None
    )
    return {
        "review": {
            "row": _entry(row, days),
            "derived": derived,
            "checks": [_to_json(one) for one in store.load_position_checks(review_id)],
            "suggestions": [_to_json(one) for one in store.load_suggestions(review_id)],
            "message_state": None if message_state is None else _to_json(message_state),
            "not_covered_read": None if not_covered is None else _to_json(not_covered),
            "playbook_snapshot": snapshot,
            "parties_given": _parties_given(store, review_id),
            "draft": _draft_help(store, row),
        }
    }


def _draft_help(store: ReviewStore, row: ReviewRow) -> dict[str, object] | None:
    """What the two check screens need to show and take back the user's fixes.

    None when the review is not a draft, or has no clauses yet.
    """
    review_id = row.review_id
    read = store.load_latest_derived(review_id, "read")
    split = store.load_latest_derived(review_id, "split")
    if row.status is not ReviewStatus.DRAFT or read is None or split is None:
        return None
    document = decode(read.output, Document, part="read")
    clauses = decode(split.output, tuple[Clause, ...], part="split")
    fixes = fixes_in_force(
        [
            decode(record.payload, ClauseFix, part="clause_fix")
            for record in store.load_raw(review_id, RawKind.CLAUSE_FIX)
        ]
    )
    kept = kept_rows(
        [
            decode(record.payload, PrivacyCorrection, part="privacy_correction")
            for record in store.load_raw(review_id, RawKind.PRIVACY_CORRECTION)
        ]
    )
    return {
        "cut_boxes": [_to_json(one) for one in find_cut_boxes(document, clauses)],
        "last_fix": _to_json(fixes[-1]) if fixes else None,
        "kept_rows": [{"kind": kind.value, "texts": list(texts)} for kind, texts in kept],
    }


def _parties_given(store: ReviewStore, review_id: ReviewId) -> int:
    records = store.load_raw(review_id, RawKind.PARTY_DETAILS)
    if not records:
        return 0
    return len(decode(records[-1].payload, tuple[Party, ...], part="party_details"))


def restore_text(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Put the real names back into the texts a page is about to show."""

    review_id = need_review_id(params)
    texts = params.get("texts")
    if not isinstance(texts, list) or not all(isinstance(text, str) for text in texts):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "texts"})
    if len(texts) > _MAX_TEXTS or any(len(text) > _MAX_TEXT for text in texts):
        raise Fault(FRAMING_BAD_PARAMS, {})
    store = context.engine.store
    row = store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    confirmed = store.load_raw(review_id, RawKind.CONFIRMED_PLACEHOLDERS)
    if not confirmed:
        return {"texts": list(texts)}
    read_record = store.load_latest_derived(review_id, "read")
    if read_record is None:
        return {"texts": list(texts)}
    document = decode(read_record.output, Document, part="derived")
    entities = decode(
        confirmed[-1].payload, tuple[PlaceholderEntity, ...], part="confirmed_placeholders"
    )
    placeholder = anonymise(document, entities)
    restored: list[str] = []
    for text in texts:
        try:
            restored.append(restore_reply(placeholder, document, text))
        except ValueError:
            restored.append(text)
    return {"texts": restored}
