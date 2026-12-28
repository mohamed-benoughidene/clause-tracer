"""The draft handlers: create and edit a Draft (S12A-M3-T7).

Input:   the context of the request and its params.
Output:  one result object: the id, the status and the counts.
Effects: writes the review, its raw records and its derived steps.
"""

from collections.abc import Mapping
from pathlib import Path

from clause_tracer.adapters.storage.codec import decode, encode
from clause_tracer.cli._wiring import new_record_id
from clause_tracer.cli.commands import (
    ListChange,
    apply_list_change,
    confirm_draft,
    make_draft,
    save_parties,
    set_private_mode,
)
from clause_tracer.cli.engine import Engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.pipeline import draft_steps
from clause_tracer.cli.practice import CONTRACT_PATH, is_practice
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.serve.errors import ServeRefusal
from clause_tracer.cli.serve.params import need_review_id, optional_str
from clause_tracer.cli.serve.session import Context
from clause_tracer.cli.serve.wire import FRAMING_BAD_PARAMS, Fault
from clause_tracer.cli.starter import STARTER_ID
from clause_tracer.core import (
    Clause,
    ClauseFix,
    ClauseFixKind,
    CorrectionAction,
    Document,
    InputTooLargeError,
    Party,
    PlaceholderEntity,
    PlaceholderKind,
    Playbook,
    PlaybookId,
    PrivacyMode,
    RawKind,
    RawRecord,
    ReviewId,
    ReviewNotFoundError,
    ReviewRow,
    ReviewStatus,
    StorageCorruptError,
    UnreadableFileError,
)
from clause_tracer.ingest import read_pasted_text, split_clauses_with_fixes
from clause_tracer.ingest.limits import MAX_FILE_BYTES

_CREATE_KEYS = frozenset({"review_id", "path", "text", "playbook_id", "parties"})
_UPDATE_KEYS = frozenset(
    {
        "review_id",
        "playbook_id",
        "private_mode",
        "parties",
        "clause_fixes",
        "privacy_changes",
        "confirm",
    }
)


# A name or an address; the page stops at the same length.
_MAX_ADDED = 300


def _check_keys(params: Mapping[str, object], allowed: frozenset[str]) -> None:
    for key in params:
        if key not in allowed:
            raise Fault(FRAMING_BAD_PARAMS, {"field": key})


def _parties(params: Mapping[str, object], review_id: ReviewId) -> tuple[Party, ...] | None:
    value = params.get("parties")
    if value is None:
        return None
    if not isinstance(value, list):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "parties"})
    parties: list[Party] = []
    for one in value:
        if not isinstance(one, dict):
            raise Fault(FRAMING_BAD_PARAMS, {"field": "parties"})
        name = one.get("name")
        address = one.get("address")
        yours = one.get("yours")
        if not isinstance(name, str) or not (address is None or isinstance(address, str)):
            raise Fault(FRAMING_BAD_PARAMS, {"field": "parties"})
        if not isinstance(yours, bool):
            raise Fault(FRAMING_BAD_PARAMS, {"field": "parties"})
        parties.append(Party(name=name, address=address, yours=yours))
    yours_count = sum(1 for party in parties if party.yours)
    if yours_count != 1 or any(not party.name.strip() for party in parties):
        raise CommandRefused("party_needs_name", {"id": review_id})
    return tuple(parties)


def _read_source(env: CliEnv, path: Path) -> tuple[bytes, str, Document]:
    try:
        with path.open("rb") as handle:
            data = handle.read(MAX_FILE_BYTES + 1)
    except OSError:
        raise UnreadableFileError({"reason": "cannot_open"}) from None
    if len(data) > MAX_FILE_BYTES:
        raise InputTooLargeError({"size_bytes": len(data), "limit_bytes": MAX_FILE_BYTES})
    name = path.name.encode("utf-8", "replace").decode("utf-8")
    return data, name, env.reader(data, name=name)


def _read_pasted(env: CliEnv, text: str) -> tuple[bytes, str, Document]:
    data = text.encode("utf-8")
    if len(data) > MAX_FILE_BYTES:
        raise InputTooLargeError({"size_bytes": len(data), "limit_bytes": MAX_FILE_BYTES})
    return data, "", read_pasted_text(text)


def _latest(engine: Engine, review_id: ReviewId, step: str, shape: object) -> object | None:
    record = engine.store.load_latest_derived(review_id, step)
    if record is None:
        return None
    return decode(record.output, shape, part="derived")  # type: ignore[arg-type]


def _draft_result(engine: Engine, review_id: ReviewId) -> Mapping[str, object]:
    row = engine.store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    clauses = _latest(engine, review_id, "split", tuple[Clause, ...])
    items = _latest(engine, review_id, "group", tuple[PlaceholderEntity, ...])
    document = _latest(engine, review_id, "read", Document)
    return {
        "review_id": str(review_id),
        "status": row.status.value,
        "clauses": len(clauses) if isinstance(clauses, tuple) else 0,
        "items": len(items) if isinstance(items, tuple) else 0,
        "warnings": len(document.warnings) if isinstance(document, Document) else 0,
    }


def _run_draft(env: CliEnv, engine: Engine, row: ReviewRow) -> None:
    playbook = engine.store.load_playbook(row.playbook_id)
    if playbook is None:
        raise CommandRefused("pick_playbook", {"id": row.review_id})
    from clause_tracer.cli.commands import _detector_for, _side_words

    flag = env.new_cancel_flag()
    steps = draft_steps(
        source_name=row.name,
        reader=env.reader,
        detector=_detector_for(env, engine, row.review_id),
        side_words=_side_words(playbook),
    )
    from clause_tracer.cli.engine import ctrl_c_cancels
    from clause_tracer.cli.runner import run_steps

    with ctrl_c_cancels(flag, enabled=env.catch_ctrl_c):
        run_steps(row.review_id, steps, engine.deps, flag)


def finish_saved_changes(env: CliEnv, engine: Engine, row: ReviewRow) -> None:
    """Run the Draft steps when a saved change of the user is newer than the privacy list.

    A change is saved first and the steps run after it, so an app that dies between the two
    leaves a list that does not show the change (Spec 4.2). Without its playbook the Draft is
    left as it is, so that the user can open it and choose another one.
    """

    if row.status is not ReviewStatus.DRAFT:
        return
    store = engine.store
    changes = [
        record.saved_at
        for kind in (RawKind.PARTY_DETAILS, RawKind.CLAUSE_FIX, RawKind.PRIVACY_CORRECTION)
        for record in store.load_raw(row.review_id, kind)
    ]
    if not changes or store.load_playbook(row.playbook_id) is None:
        return
    group = store.load_latest_derived(row.review_id, "group")
    is_list_newer = group is not None and group.finished_at > max(changes)
    if not is_list_newer:
        _run_draft(env, engine, row)


def create_draft(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Make one Draft, or return the Draft that this id already made."""

    _check_keys(params, _CREATE_KEYS)
    review_id = need_review_id(params)
    path = optional_str(params, "path")
    text = optional_str(params, "text")
    if (path is None) == (text is None):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "path"})
    if path == "" or text == "":
        raise Fault(FRAMING_BAD_PARAMS, {"field": "path" if path == "" else "text"})
    playbook_id = PlaybookId(optional_str(params, "playbook_id") or str(STARTER_ID))
    parties = _parties(params, review_id)
    if is_practice(review_id):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "review_id"})
    engine = context.engine
    env = context.env
    if engine.store.load_review(review_id) is not None:
        return _draft_result(engine, review_id)
    if engine.store.load_playbook(playbook_id) is None:
        raise CommandRefused("pick_playbook", {"id": review_id})
    if path is not None:
        data, name, document = _read_source(env, Path(path))
    else:
        assert text is not None
        data, name, document = _read_pasted(env, text)
    make_draft(
        env,
        engine,
        review_id=review_id,
        data=data,
        name=name,
        playbook_id=playbook_id,
        document=document,
    )
    if parties is not None:
        save_parties(env, engine, review_id, parties)
        _run_draft(env, engine, _row(engine, review_id))
    return _draft_result(engine, review_id)


def start_over(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Make a new Draft from the file of a review, which stays as it is (Spec 4.2).

    The Draft takes the name, the file and the playbook choice, and no other choice of the
    user. The text is the one that the first review read: its name can have changed since, so
    it no longer tells the kind of the file. A playbook that was deleted stays the choice, and
    New review asks for another one. A new id that is already made gives its Draft again.
    """

    _check_keys(params, frozenset({"review_id", "new_review_id"}))
    old_id = need_review_id(params)
    new_id = need_review_id(params, "new_review_id")
    if new_id == old_id or is_practice(new_id):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "new_review_id"})
    engine = context.engine
    store = engine.store
    row = _row(engine, old_id)
    if store.load_review(new_id) is not None:
        return _draft_result(engine, new_id)
    document = _latest(engine, old_id, "read", Document)
    sources = store.load_raw(old_id, RawKind.SOURCE_FILE)
    if not isinstance(document, Document) or not sources:
        raise StorageCorruptError({"part": "source_file"})
    snapshots = store.load_raw(old_id, RawKind.PLAYBOOK_SNAPSHOT)
    make_draft(
        context.env,
        engine,
        review_id=new_id,
        data=sources[-1].payload,
        name=CONTRACT_PATH.name if is_practice(old_id) else row.name,
        playbook_id=row.playbook_id,
        document=document,
        deleted_playbook=(
            decode(snapshots[-1].payload, Playbook, part="playbook_snapshot") if snapshots else None
        ),
    )
    return _draft_result(engine, new_id)


def _row(engine: Engine, review_id: ReviewId) -> ReviewRow:
    row = engine.store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    return row


def _clause_fixes(params: Mapping[str, object]) -> tuple[ClauseFix, ...]:
    value = params.get("clause_fixes")
    if value is None:
        return ()
    if not isinstance(value, list):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "clause_fixes"})
    fixes: list[ClauseFix] = []
    for one in value:
        if not isinstance(one, dict) or set(one) != {"kind", "offset"}:
            raise Fault(FRAMING_BAD_PARAMS, {"field": "clause_fixes"})
        kind = one["kind"]
        offset = one["offset"]
        if (
            kind not in list(ClauseFixKind)
            or isinstance(offset, bool)
            or not isinstance(offset, int)
        ):
            raise Fault(FRAMING_BAD_PARAMS, {"field": "clause_fixes"})
        fixes.append(ClauseFix(kind=ClauseFixKind(kind), offset=offset))
    return tuple(fixes)


def _privacy_changes(params: Mapping[str, object]) -> tuple[ListChange, ...]:
    value = params.get("privacy_changes")
    if value is None:
        return ()
    if not isinstance(value, list):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "privacy_changes"})
    changes: list[ListChange] = []
    for one in value:
        if not isinstance(one, dict):
            raise Fault(FRAMING_BAD_PARAMS, {"field": "privacy_changes"})
        action = one.get("action")
        if action not in ("add", "keep", "restore", "merge", "split"):
            raise Fault(FRAMING_BAD_PARAMS, {"field": "privacy_changes"})
        rows = one.get("rows", [])
        if not isinstance(rows, list) or not all(
            isinstance(row, int) and not isinstance(row, bool) for row in rows
        ):
            raise Fault(FRAMING_BAD_PARAMS, {"field": "privacy_changes"})
        kind = one.get("kind")
        name = one.get("name")
        text = one.get("text")
        is_a_typed_text = isinstance(text, str) and len(text) <= _MAX_ADDED
        if text is not None and not (action == "add" and is_a_typed_text):
            raise Fault(FRAMING_BAD_PARAMS, {"field": "privacy_changes"})
        try:
            changes.append(
                ListChange(
                    action=CorrectionAction(action),
                    kind=PlaceholderKind(kind) if isinstance(kind, str) else None,
                    rows=tuple(rows),
                    name=name if isinstance(name, int) else None,
                    text=text if isinstance(text, str) else None,
                )
            )
        except ValueError:
            raise Fault(FRAMING_BAD_PARAMS, {"field": "privacy_changes"}) from None
    return tuple(changes)


def _saved_fixes(engine: Engine, review_id: ReviewId) -> tuple[ClauseFix, ...]:
    return tuple(
        decode(record.payload, ClauseFix, part="clause_fix")
        for record in engine.store.load_raw(review_id, RawKind.CLAUSE_FIX)
    )


def update_draft(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Edit one Draft, in the fixed order of effects, and return its counts."""

    _check_keys(params, _UPDATE_KEYS)
    review_id = need_review_id(params)
    engine = context.engine
    env = context.env
    row = _row(engine, review_id)
    if row.status is not ReviewStatus.DRAFT:
        raise CommandRefused("not_a_draft", {"id": review_id, "status": row.status.value})
    changed = False

    # Check every param before the first effect, so a bad param saves nothing.
    playbook_id = optional_str(params, "playbook_id")
    selected = None
    if playbook_id is not None:
        selected = engine.store.load_playbook(PlaybookId(playbook_id))
        if selected is None:
            raise CommandRefused("pick_playbook", {"id": review_id})
    private_mode = optional_str(params, "private_mode")
    if private_mode is not None and private_mode not in ("on", "off"):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "private_mode"})
    parties = _parties(params, review_id)
    fixes = _clause_fixes(params)
    changes = _privacy_changes(params)
    confirm = params.get("confirm")
    if confirm is not None and not isinstance(confirm, bool):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "confirm"})
    if fixes:
        read = _latest(engine, review_id, "read", Document)
        if not isinstance(read, Document):
            raise ReviewNotFoundError({"review_id": review_id})
        try:
            split_clauses_with_fixes(read, (*_saved_fixes(engine, review_id), *fixes))
        except ValueError:
            raise ServeRefusal("bad_fix", {"review_id": review_id}) from None

    if selected is not None:
        engine.store.set_playbook_id(review_id, selected.id, env.clock.now())
        changed = True

    if private_mode is not None:
        before = row.privacy_mode
        set_private_mode(env, engine, review_id, PrivacyMode(private_mode))
        row = _row(engine, review_id)
        changed = changed or row.privacy_mode is not before

    if parties is not None:
        save_parties(env, engine, review_id, parties)
        changed = True

    if fixes:
        for fix in fixes:
            engine.store.save_raw(
                RawRecord(
                    record_id=new_record_id(),
                    schema_version=1,
                    review_id=review_id,
                    kind=RawKind.CLAUSE_FIX,
                    payload=encode(fix),
                    saved_at=env.clock.now(),
                )
            )
        changed = True

    for change in changes:
        apply_list_change(env, engine, review_id, change)
        changed = True

    if changed:
        _run_draft(env, engine, _row(engine, review_id))

    if confirm:
        # The user confirms the list that was shown, so a list made only now is refused.
        shown = engine.store.load_latest_derived(review_id, "group")
        _run_draft(env, engine, _row(engine, review_id))
        current = engine.store.load_latest_derived(review_id, "group")
        is_shown = shown is not None and current is not None and shown.output == current.output
        if not (changed or is_shown):
            raise CommandRefused("confirm_stale", {"id": review_id})
        confirm_draft(env, engine, review_id)
    return _draft_result(engine, review_id)
