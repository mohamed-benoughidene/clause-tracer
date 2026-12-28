"""The commands of the command line (S6-M5-T8 and later).

Each command checks what it can before the engine opens, then works inside
`open_engine`, and returns an `ExitCode`. No contract text and no real
name is printed.
"""

import contextlib
import dataclasses
import logging
import re
import unicodedata
import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import TextIO, cast

from clause_tracer import __version__
from clause_tracer.adapters.storage.codec import decode, encode
from clause_tracer.cli._wiring import new_record_id
from clause_tracer.cli.engine import (
    Engine,
    ctrl_c_cancels,
    open_engine,
    run_auto_delete,
    stored_key,
)
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode, exit_code_for
from clause_tracer.cli.keys import OPENROUTER_KEY_ID
from clause_tracer.cli.logs import is_closed_output, log_error, report_error
from clause_tracer.cli.pipeline import NoDetector, draft_steps, sent_steps
from clause_tracer.cli.playbook_file import MAX_PLAYBOOK_BYTES, read_playbook_file
from clause_tracer.cli.recorded_detector import RecordedDetector
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.runner import check_steps, run_sent_review, run_steps
from clause_tracer.cli.starter import STARTER_ID
from clause_tracer.cli.steps import StepSpec
from clause_tracer.cli.words import message_line, plain_words
from clause_tracer.core import (
    Clause,
    ClauseTracerError,
    CorrectionAction,
    Document,
    Doubt,
    DoubtCode,
    InputTooLargeError,
    LinkMap,
    ModelServiceError,
    Party,
    PiiDetector,
    PiiSource,
    PiiSuggestion,
    PlaceholderEntity,
    PlaceholderKind,
    Playbook,
    PlaybookFormatError,
    PlaybookId,
    PrivacyCorrection,
    PrivacyMode,
    RawKind,
    RawRecord,
    ReviewId,
    ReviewNotFoundError,
    ReviewRow,
    ReviewStatus,
    ReviewStore,
    Span,
    StorageCorruptError,
    UnreadableFileError,
    fold_for_matching,
    without_why_notes,
)
from clause_tracer.core.status_moves import PRIVATE_MODE_STATUSES
from clause_tracer.ingest.limits import MAX_FILE_BYTES
from clause_tracer.privacy import find_doubts, find_typed, kept_rows

HIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp", "Cs"})


class LogFaults:
    """Log a fault while the engine is open, then let it pass."""

    def __init__(self, logger: logging.Logger) -> None:
        self._logger = logger
        self.review_id: ReviewId | None = None

    def __enter__(self) -> "LogFaults":
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if not isinstance(error, Exception):
            return
        is_a_refusal = isinstance(error, CommandRefused)
        if is_a_refusal or is_closed_output(error):
            return
        log_error(
            self._logger,
            error=error,
            exit_code=exit_code_for(error),
            review_id=self.review_id,
            step=None,
        )


def screen_text(text: str) -> str:
    """Text as the screen may show it: a hidden character becomes one space."""

    return "".join(
        " " if unicodedata.category(character) in HIDDEN_CATEGORIES else character
        for character in text
    )


def _detector_for(env: CliEnv, engine: Engine, review_id: ReviewId) -> PiiDetector:
    """The detector for one review: a store of the findings, unless it finds nothing."""

    if isinstance(env.detector, NoDetector):
        return env.detector
    return RecordedDetector(
        inner=env.detector,
        name=env.detector_name,
        store=engine.store,
        review_id=review_id,
        clock=env.clock,
        new_record_id=engine.deps.new_record_id,
    )


def _side_words(playbook: Playbook) -> frozenset[str]:
    """The words of the playbook's side, as plain data for the find step."""

    return frozenset(re.findall(r"[^\W\d_]+", playbook.side.casefold()))


def review(env: CliEnv, *, input_path: Path, playbook_path: Path | None) -> ExitCode:
    """Save a Draft for one contract file, then run its Draft steps."""

    imported: Playbook | None = None
    if playbook_path is not None:
        try:
            with playbook_path.open("rb") as handle:
                playbook_data = handle.read(MAX_PLAYBOOK_BYTES + 1)
        except OSError:
            raise PlaybookFormatError({"reason": "unreadable"}) from None
        imported = read_playbook_file(playbook_data, playbook_id=PlaybookId(uuid.uuid4().hex))
        _line(
            env.stdout,
            plain_words(
                "playbook_imported",
                None,
                {
                    "name": screen_text(imported.name),
                    "side": screen_text(imported.side),
                    "positions": len(imported.positions),
                },
            ),
        )

    try:
        with input_path.open("rb") as handle:
            data = handle.read(MAX_FILE_BYTES + 1)
    except OSError:
        raise UnreadableFileError({"reason": "cannot_open"}) from None
    if len(data) > MAX_FILE_BYTES:
        raise InputTooLargeError({"size_bytes": len(data), "limit_bytes": MAX_FILE_BYTES})
    name = input_path.name.encode("utf-8", "replace").decode("utf-8")
    document = env.reader(data, name=name)

    with open_engine(env) as engine, LogFaults(engine.logger) as faults:
        playbook_id = STARTER_ID
        if imported is not None:
            playbook_id = imported.id
            for playbook in engine.store.list_playbooks():
                same = dataclasses.replace(playbook, id=imported.id) == imported
                if not playbook.starter and same:
                    playbook_id = playbook.id
                    break
            else:
                engine.store.save_playbook(imported)
        review_id = ReviewId(uuid.uuid4().hex)
        faults.review_id = review_id
        for warning in document.warnings:
            values = {"n": warning.page} if warning.page is not None else {}
            _line(env.stderr, message_line(warning.code, None, values))
        counts = make_draft(
            env,
            engine,
            review_id=review_id,
            data=data,
            name=name,
            playbook_id=playbook_id,
            document=document,
        )

    _line(
        env.stdout,
        plain_words(
            "draft_saved",
            None,
            {"id": review_id, **cast(Mapping[str, str | int], counts)},
        ),
    )
    _line(env.stdout, plain_words("next_privacy", None, {"id": review_id}))
    return ExitCode.OK


def _line(stream: TextIO, text: str) -> None:
    stream.write(text + "\n")
    stream.flush()


def make_draft(
    env: CliEnv,
    engine: Engine,
    *,
    review_id: ReviewId,
    data: bytes,
    name: str,
    playbook_id: PlaybookId,
    document: Document,
    deleted_playbook: Playbook | None = None,
) -> Mapping[str, object]:
    """Save a Draft row and its source, then run its Draft steps.

    Input:   the engine, the id the window chose, the file bytes, its name,
             the playbook and the document already read. `deleted_playbook` is
             the saved copy of a playbook that is no longer in the store.
    Output:  the counts of clauses, privacy items and warnings.
    Raises:  `pick_playbook` when the playbook is gone, and what a step raises.
    Effects: writes the review, its source and its derived steps.
    """

    now = env.clock.now()
    try:
        engine.store.create_review(
            ReviewRow(
                review_id=review_id,
                schema_version=1,
                name=name,
                status=ReviewStatus.DRAFT,
                playbook_id=playbook_id,
                privacy_mode=(
                    PrivacyMode.ON if engine.settings.private_mode_default else PrivacyMode.OFF
                ),
                created_at=now,
                last_change=now,
            )
        )
        engine.store.save_raw(
            RawRecord(
                record_id=new_record_id(),
                schema_version=1,
                review_id=review_id,
                kind=RawKind.SOURCE_FILE,
                payload=data,
                saved_at=now,
            )
        )
    except BaseException:
        with contextlib.suppress(Exception):
            engine.store.delete_review(review_id)
        raise

    flag = env.new_cancel_flag()
    draft_playbook = engine.store.load_playbook(playbook_id) or deleted_playbook
    if draft_playbook is None:
        raise CommandRefused("pick_playbook", {"id": review_id})
    with ctrl_c_cancels(flag, enabled=env.catch_ctrl_c):
        outputs = run_steps(
            review_id,
            draft_steps(
                source_name=name,
                reader=env.reader,
                detector=_detector_for(env, engine, review_id),
                already_read=document,
                side_words=_side_words(draft_playbook),
            ),
            engine.deps,
            flag,
        )
    return {
        "clauses": len(outputs["split"]),  # type: ignore[arg-type]
        "items": len(outputs["group"]),  # type: ignore[arg-type]
        "warnings": len(document.warnings),
    }


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class PrivacyItem:
    """One placeholder in the privacy list of a Draft."""

    row: int
    placeholder: str
    variants: tuple[str, ...]
    places: int
    doubt: Doubt | None


def privacy_items(
    document: Document,
    entities: Sequence[PlaceholderEntity],
    doubts: Sequence[Doubt] = (),
) -> tuple[PrivacyItem, ...]:
    """One list item per entity, in order."""

    items: list[PrivacyItem] = []
    for row, entity in enumerate(entities, start=1):
        variants: list[str] = []
        seen: set[str] = set()
        for span in sorted(entity.spans, key=lambda one: one.start):
            text = document.text[span.start : span.end]
            if text not in seen:
                seen.add(text)
                variants.append(text)
        doubt = next(
            (
                one
                for one in doubts
                if any(
                    span.start <= one.span.start and one.span.end <= span.end
                    for span in entity.spans
                )
            ),
            None,
        )
        items.append(
            PrivacyItem(
                row=row,
                placeholder=plain_words(
                    "placeholder_label", entity.kind.value, {"number": entity.number}
                ),
                variants=tuple(variants),
                places=len(entity.spans),
                doubt=doubt,
            )
        )
    return tuple(items)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class ListChange:
    """One change the user asks for on the privacy list."""

    action: CorrectionAction
    kind: PlaceholderKind | None
    rows: tuple[int, ...]
    name: int | None
    text: str | None = None


def _doubt_lines(
    is_terminal: bool,
    text: str,
    entities: Sequence[PlaceholderEntity],
    doubts: Sequence[Doubt],
    clauses: Sequence[Clause],
) -> tuple[str, ...]:
    """One line for each doubt: on its row, or at the clause that holds it."""

    lines: list[str] = []
    seen: set[tuple[int, DoubtCode]] = set()
    for doubt in doubts:
        row = _row_holding(entities, doubt.span)
        if row is not None:
            if (row, doubt.code) in seen:
                continue
            seen.add((row, doubt.code))
            lines.append(plain_words("doubt_row", doubt.code.value, {"row": row}))
            continue
        clause = next(
            (
                one
                for one in clauses
                if one.span.start <= doubt.span.start and doubt.span.end <= one.span.end
            ),
            None,
        )
        top = "" if clause is not None else "_top"
        clause_id = "" if clause is None else clause.id
        if not is_terminal:
            lines.append(plain_words("doubt_place", f"hidden{top}", {"clause": clause_id}))
            continue
        doubted = text[doubt.span.start : doubt.span.end]
        lines.append(
            plain_words(
                "doubt_place",
                f"{doubt.code.value}{top}",
                {"clause": clause_id, "text": doubted},
            )
        )
    return tuple(lines)


def _row_holding(entities: Sequence[PlaceholderEntity], span: Span) -> int | None:
    """The number of the row that holds a span, or none."""

    for row, entity in enumerate(entities, start=1):
        if any(one.start <= span.start and span.end <= one.end for one in entity.spans):
            return row
    return None


def privacy(
    env: CliEnv,
    *,
    review_id: ReviewId,
    confirm: bool,
    party: bool = False,
    change: ListChange | None = None,
    private_mode: PrivacyMode | None = None,
) -> ExitCode:
    """Show the privacy list of a Draft, or confirm it, or type its parties, or change it.

    With `private_mode`, it only sets the private mode of the Draft (Spec 8.2).
    """

    with open_engine(env) as engine, LogFaults(engine.logger) as faults:
        faults.review_id = review_id
        row = engine.store.load_review(review_id)
        if row is None:
            raise ReviewNotFoundError({"review_id": review_id})
        allowed_statuses = (
            PRIVATE_MODE_STATUSES if private_mode is not None else frozenset({ReviewStatus.DRAFT})
        )
        if row.status not in allowed_statuses:
            raise CommandRefused(
                "not_a_draft",
                {
                    "id": review_id,
                    "status": plain_words("status", row.status.value, {}),
                },
            )
        if private_mode is not None:
            set_private_mode(env, engine, review_id, private_mode)
            saved_row = engine.store.load_review(review_id)
            assert saved_row is not None
            key = "private_is_on" if saved_row.privacy_mode is PrivacyMode.ON else "private_is_off"
            _line(env.stdout, plain_words(key, None, {"id": review_id}))
            return ExitCode.OK
        playbook = engine.store.load_playbook(row.playbook_id)
        if playbook is None:
            raise CommandRefused("pick_playbook", {"id": review_id})
        if party:
            parties = _ask_parties(env, playbook.side, review_id)
            save_parties(env, engine, review_id, parties)
            _line(env.stdout, plain_words("party_saved", None, {}))
        has_party = bool(engine.store.load_raw(review_id, RawKind.PARTY_DETAILS))
        flag = env.new_cancel_flag()
        steps = draft_steps(
            source_name=row.name,
            reader=env.reader,
            detector=_detector_for(env, engine, review_id),
            side_words=_side_words(playbook),
        )
        if change is None:
            with ctrl_c_cancels(flag, enabled=env.catch_ctrl_c):
                outputs = run_steps(review_id, steps, engine.deps, flag)
        else:
            apply_list_change(env, engine, review_id, change)
            with ctrl_c_cancels(flag, enabled=env.catch_ctrl_c):
                outputs = run_steps(review_id, steps, engine.deps, flag)
            saved_change = _saved_corrections(engine.store, review_id)[-1]
            if saved_change.action is CorrectionAction.ADD:
                hits = find_typed(cast(Document, outputs["read"]).text, saved_change.texts[0])
                if hits:
                    _print_added(env, len(hits), hits[0], outputs)
        if confirm:
            confirm_draft(env, engine, review_id)
            _line(env.stdout, plain_words("privacy_confirmed", None, {"id": review_id}))
            return ExitCode.OK

        document = cast(Document, outputs["read"])
        entities = cast(tuple[PlaceholderEntity, ...], outputs["group"])
        clauses = cast(tuple[Clause, ...], outputs["split"])
        link_map = cast(LinkMap, outputs["links"])
        doubts = find_doubts(document, entities, link_map.terms)
        items = privacy_items(document, entities, doubts)
        _line(
            env.stdout,
            plain_words("privacy_heading", None, {"id": review_id, "count": len(items)}),
        )
        if not items:
            _line(env.stdout, plain_words("privacy_empty", None, {"id": review_id}))
        else:
            for item in items:
                _print_item(env, item)
            if not env.stdout_is_terminal:
                _line(env.stdout, plain_words("privacy_hidden_note", None, {}))
        kept = kept_rows(_saved_corrections(engine.store, review_id))
        if kept:
            _line(env.stdout, plain_words("kept_heading", None, {}))
            for number, (_kind, texts) in enumerate(kept, start=1):
                if env.stdout_is_terminal:
                    variants = " / ".join(screen_text(one) for one in texts)
                    _line(
                        env.stdout,
                        plain_words("kept_row", None, {"row": number, "variants": variants}),
                    )
                else:
                    _line(env.stdout, plain_words("kept_row", "hidden", {"row": number}))
        doubt_lines = _doubt_lines(env.stdout_is_terminal, document.text, entities, doubts, clauses)
        if doubt_lines:
            _line(env.stdout, plain_words("doubt_heading", None, {}))
            for text in doubt_lines:
                _line(env.stdout, text)
        _line(env.stdout, plain_words("privacy_caution", None, {}))
        _line(env.stdout, plain_words("change_hint", None, {"id": review_id}))
        if has_party:
            _line(env.stdout, plain_words("next_confirm", None, {"id": review_id}))
        else:
            _line(env.stdout, plain_words("next_party", None, {"id": review_id}))
    return ExitCode.OK


def set_private_mode(env: CliEnv, engine: Engine, review_id: ReviewId, mode: PrivacyMode) -> None:
    """Turn private mode on at once, or off after one question that asks for "yes"."""

    if mode is PrivacyMode.OFF:
        asked = env.ask_yes_no(plain_words("private_off_ask", None, {}) + " ")
        if not asked:
            mode = PrivacyMode.ON
    engine.store.set_privacy_mode(review_id, mode, env.clock.now())


def save_parties(
    env: CliEnv, engine: Engine, review_id: ReviewId, parties: tuple[Party, ...]
) -> None:
    """Save party details when they changed, and mark the review changed."""

    if _latest_parties(engine.store, review_id) == parties:
        return
    engine.store.save_raw(
        RawRecord(
            record_id=new_record_id(),
            schema_version=1,
            review_id=review_id,
            kind=RawKind.PARTY_DETAILS,
            payload=encode(parties),
            saved_at=env.clock.now(),
        )
    )
    engine.store.mark_changed(review_id, env.clock.now())


def apply_list_change(env: CliEnv, engine: Engine, review_id: ReviewId, change: ListChange) -> None:
    """Make one change to the privacy list and save it as a raw record."""

    row = engine.store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    playbook = engine.store.load_playbook(row.playbook_id)
    if playbook is None:
        raise CommandRefused("pick_playbook", {"id": review_id})
    flag = env.new_cancel_flag()
    steps = draft_steps(
        source_name=row.name,
        reader=env.reader,
        detector=_detector_for(env, engine, review_id),
        side_words=_side_words(playbook),
    )
    with ctrl_c_cancels(flag, enabled=env.catch_ctrl_c):
        outputs = run_steps(review_id, steps, engine.deps, flag)
    corrections = _saved_corrections(engine.store, review_id)
    correction, _hits = _make_correction(env, review_id, change, outputs, corrections)
    _save_correction(engine.store, review_id, correction, env.clock.now())


def confirm_draft(env: CliEnv, engine: Engine, review_id: ReviewId) -> None:
    """Confirm the privacy list of a Draft, after a party check."""

    row = engine.store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    playbook = engine.store.load_playbook(row.playbook_id)
    if playbook is None:
        raise CommandRefused("pick_playbook", {"id": review_id})
    flag = env.new_cancel_flag()
    steps = draft_steps(
        source_name=row.name,
        reader=env.reader,
        detector=_detector_for(env, engine, review_id),
        side_words=_side_words(playbook),
    )
    with ctrl_c_cancels(flag, enabled=env.catch_ctrl_c):
        outputs = run_steps(review_id, steps, engine.deps, flag)
    if not engine.store.load_raw(review_id, RawKind.PARTY_DETAILS):
        raise CommandRefused("need_party", {"id": review_id})
    _confirm_privacy(engine.store, review_id, outputs["group"], env.clock.now())


def why_notes_of(playbook: Playbook, *, send_why_notes: bool) -> dict[str, str]:
    """The notes that the text step may read, by position id: none while the switch is off.

    The playbook snapshot never holds a note (12d-M3-T1, Spec 8.1).
    """

    if not send_why_notes:
        return {}
    return {
        str(position.id): position.why_note
        for position in playbook.positions
        if position.why_note is not None
    }


def save_why_notes(
    store: ReviewStore,
    review_id: ReviewId,
    playbook: Playbook,
    *,
    send_why_notes: bool,
    now: datetime,
) -> None:
    """Save the run's notes, unless the last saved ones are the same or nothing is to be saved.

    With nothing saved and the switch off, nothing is saved. A change of the notes
    alone makes only the text step run again (12d-M3-T1).
    """

    notes = why_notes_of(playbook, send_why_notes=send_why_notes)
    saved = store.load_raw(review_id, RawKind.WHY_NOTES)
    if not saved and not notes:
        return
    if saved and decode(saved[-1].payload, dict[str, str], part="why_notes") == notes:
        return
    store.save_raw(
        RawRecord(
            record_id=new_record_id(),
            schema_version=1,
            review_id=review_id,
            kind=RawKind.WHY_NOTES,
            payload=encode(notes),
            saved_at=now,
        )
    )


def prepare_send(env: CliEnv, engine: Engine, row: ReviewRow) -> None:
    """Check a Draft before sending, run its steps, and save the playbook snapshot."""

    review_id = row.review_id
    if row.status is not ReviewStatus.DRAFT:
        raise CommandRefused(
            "not_a_draft",
            {
                "id": review_id,
                "status": plain_words("status", row.status.value, {}),
            },
        )
    if not engine.store.load_raw(review_id, RawKind.CONFIRMED_PLACEHOLDERS):
        raise CommandRefused("not_confirmed", {"id": review_id})
    flag = env.new_cancel_flag()
    playbook = engine.store.load_playbook(row.playbook_id)
    if playbook is None:
        raise CommandRefused("pick_playbook", {"id": review_id})
    steps = draft_steps(
        source_name=row.name,
        reader=env.reader,
        detector=_detector_for(env, engine, review_id),
        side_words=_side_words(playbook),
    )
    with ctrl_c_cancels(flag, enabled=env.catch_ctrl_c):
        outputs = run_steps(review_id, steps, engine.deps, flag)
    latest = engine.store.load_raw(review_id, RawKind.CONFIRMED_PLACEHOLDERS)[-1]
    if encode(outputs["group"]) != latest.payload:
        raise CommandRefused("confirm_stale", {"id": review_id})
    # The snapshot is taken at the Start that runs the review (Spec 6.3). A Start that was refused
    # later, for example with no key saved, may have left one of a playbook that changed since.
    # No step reads a note, so the review keeps none.
    snapshot = encode(without_why_notes(playbook))
    snapshots = engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)
    if not snapshots or snapshots[-1].payload != snapshot:
        engine.store.save_raw(
            RawRecord(
                record_id=new_record_id(),
                schema_version=1,
                review_id=review_id,
                kind=RawKind.PLAYBOOK_SNAPSHOT,
                payload=snapshot,
                saved_at=env.clock.now(),
            )
        )
    save_why_notes(
        engine.store,
        review_id,
        playbook,
        send_why_notes=engine.settings.send_why_notes,
        now=env.clock.now(),
    )


def _ask_line(env: CliEnv, key: str, values: dict[str, str | int]) -> str:
    """Ask one question with the words of `key`, and give an empty line at the end."""

    line = env.read_line(plain_words(key, None, values))
    return "" if line is None else line


def _ask_parties(env: CliEnv, side: str, review_id: ReviewId) -> tuple[Party, ...]:
    """Ask the user's party first, then the other parties until a name is empty."""

    your_name = _ask_line(env, "ask_your_name", {"side": side})
    if not your_name.strip():
        raise CommandRefused("party_needs_name", {"id": review_id})
    your_address = _ask_line(env, "ask_address", {})
    parties = [
        Party(
            name=your_name,
            address=your_address if your_address.strip() else None,
            yours=True,
        )
    ]
    while True:
        name = _ask_line(env, "ask_other_name", {})
        if not name.strip():
            break
        address = _ask_line(env, "ask_address", {})
        parties.append(
            Party(
                name=name,
                address=address if address.strip() else None,
                yours=False,
            )
        )
    return tuple(parties)


def _latest_parties(store: ReviewStore, review_id: ReviewId) -> tuple[Party, ...]:
    """The newest saved party details, or none."""

    records = store.load_raw(review_id, RawKind.PARTY_DETAILS)
    if not records:
        return ()
    return decode(records[-1].payload, tuple[Party, ...], part="party_details")


def _confirm_privacy(store: ReviewStore, review_id: ReviewId, group: object, now: datetime) -> None:
    payload = encode(group)
    saved = store.load_raw(review_id, RawKind.CONFIRMED_PLACEHOLDERS)
    if saved and saved[-1].payload == payload:
        store.mark_changed(review_id, now)
        return
    store.save_raw(
        RawRecord(
            record_id=new_record_id(),
            schema_version=1,
            review_id=review_id,
            kind=RawKind.CONFIRMED_PLACEHOLDERS,
            payload=payload,
            saved_at=now,
        )
    )
    store.mark_changed(review_id, now)


def _make_correction(
    env: CliEnv,
    review_id: ReviewId,
    change: ListChange,
    outputs: Mapping[str, object],
    corrections: tuple[PrivacyCorrection, ...],
) -> tuple[PrivacyCorrection, tuple[Span, ...]]:
    """One change as its record, and the places it adds to the list."""

    if change.action is CorrectionAction.ADD:
        return _add_correction(env, review_id, change, outputs)
    if change.action is CorrectionAction.KEEP:
        return _keep_correction(review_id, change, outputs), ()
    if change.action is CorrectionAction.RESTORE:
        return _restore_correction(review_id, change, corrections), ()
    if change.action is CorrectionAction.MERGE:
        return _merge_correction(review_id, change, outputs), ()
    if change.action is CorrectionAction.SPLIT:
        return _split_correction(review_id, change, outputs), ()
    raise ValueError("this change is not built yet")


def _add_correction(
    env: CliEnv,
    review_id: ReviewId,
    change: ListChange,
    outputs: Mapping[str, object],
) -> tuple[PrivacyCorrection, tuple[Span, ...]]:
    """Add a typed text that no finder marked, and give the places it hit."""

    if change.kind is None:
        raise ValueError("an add change names its kind")
    document = cast(Document, outputs["read"])
    entities = cast(tuple[PlaceholderEntity, ...], outputs["group"])
    typed = _ask_line(env, "ask_add", {}) if change.text is None else change.text
    if not typed.strip():
        raise CommandRefused("add_empty", {})
    hits = find_typed(document.text, typed)
    if not hits:
        raise CommandRefused("add_not_found", {})

    def inside_a_list_span(hit: Span) -> bool:
        return any(
            place.start <= hit.start and hit.end <= place.end
            for entity in entities
            for place in entity.spans
        )

    inside_the_list = all(inside_a_list_span(hit) for hit in hits)
    if inside_the_list:
        raise CommandRefused("add_already", {"id": review_id})
    return (
        PrivacyCorrection(action=CorrectionAction.ADD, kind=change.kind, texts=(typed,)),
        hits,
    )


def _keep_correction(
    review_id: ReviewId, change: ListChange, outputs: Mapping[str, object]
) -> PrivacyCorrection:
    """Leave one row of the list in the text."""

    document = cast(Document, outputs["read"])
    entities = cast(tuple[PlaceholderEntity, ...], outputs["group"])
    findings = cast(tuple[PiiSuggestion, ...], outputs["find"])
    items = privacy_items(document, entities)
    row = change.rows[0]
    if row < 1 or row > len(items):
        raise CommandRefused("bad_row", {"id": review_id, "row": row})
    entity = entities[row - 1]
    party_spans = [item.span for item in findings if item.source is PiiSource.PARTY_DETAILS]
    touches_a_party = any(
        span.start < party.end and party.start < span.end
        for span in entity.spans
        for party in party_spans
    )
    if touches_a_party:
        raise CommandRefused("keep_party", {"id": review_id, "row": row})
    return PrivacyCorrection(
        action=CorrectionAction.KEEP,
        kind=entity.kind,
        texts=items[row - 1].variants,
    )


def _restore_correction(
    review_id: ReviewId, change: ListChange, corrections: tuple[PrivacyCorrection, ...]
) -> PrivacyCorrection:
    """Replace the names of one unticked line again."""

    lines = kept_rows(corrections)
    line = change.rows[0]
    if line < 1 or line > len(lines):
        raise CommandRefused("bad_kept_row", {"id": review_id, "row": line})
    kind, texts = lines[line - 1]
    return PrivacyCorrection(action=CorrectionAction.RESTORE, kind=kind, texts=texts)


def _merge_correction(
    review_id: ReviewId, change: ListChange, outputs: Mapping[str, object]
) -> PrivacyCorrection:
    """Join two rows of the list into one placeholder."""

    document = cast(Document, outputs["read"])
    entities = cast(tuple[PlaceholderEntity, ...], outputs["group"])
    items = privacy_items(document, entities)
    first, second = change.rows
    for row in (first, second):
        if row < 1 or row > len(items):
            raise CommandRefused("bad_row", {"id": review_id, "row": row})
    if first == second:
        raise CommandRefused("same_row", {})
    left = items[first - 1]
    right = items[second - 1]
    if entities[first - 1].kind is not entities[second - 1].kind:
        raise CommandRefused("same_kind", {"first": first, "second": second})
    return PrivacyCorrection(
        action=CorrectionAction.MERGE,
        kind=entities[first - 1].kind,
        texts=(*left.variants, *right.variants),
    )


def _split_correction(
    review_id: ReviewId, change: ListChange, outputs: Mapping[str, object]
) -> PrivacyCorrection:
    """Take one name out of a row, into its own placeholder."""

    document = cast(Document, outputs["read"])
    entities = cast(tuple[PlaceholderEntity, ...], outputs["group"])
    items = privacy_items(document, entities)
    row = change.rows[0]
    if row < 1 or row > len(items):
        raise CommandRefused("bad_row", {"id": review_id, "row": row})
    item = items[row - 1]
    name = change.name
    if name is None or name < 1 or name > len(item.variants):
        raise CommandRefused(
            "bad_variant",
            {"id": review_id, "row": row, "variant": name if name is not None else 0},
        )
    folded = {fold_for_matching(" ".join(one.split())).text for one in item.variants}
    if len(folded) == 1:
        raise CommandRefused("split_one", {"id": review_id, "row": row})
    return PrivacyCorrection(
        action=CorrectionAction.SPLIT,
        kind=entities[row - 1].kind,
        texts=(item.variants[name - 1],),
    )


def _saved_corrections(store: ReviewStore, review_id: ReviewId) -> tuple[PrivacyCorrection, ...]:
    """Every saved change of a review, in order."""

    return tuple(
        decode(record.payload, PrivacyCorrection, part="privacy_correction")
        for record in store.load_raw(review_id, RawKind.PRIVACY_CORRECTION)
    )


def _save_correction(
    store: ReviewStore, review_id: ReviewId, correction: PrivacyCorrection, now: datetime
) -> None:
    """Save one change as a new raw record, and mark the review changed."""

    store.save_raw(
        RawRecord(
            record_id=new_record_id(),
            schema_version=1,
            review_id=review_id,
            kind=RawKind.PRIVACY_CORRECTION,
            payload=encode(correction),
            saved_at=now,
        )
    )
    store.mark_changed(review_id, now)


def _print_added(env: CliEnv, places: int, span: Span, outputs: Mapping[str, object]) -> None:
    """Say how many places the added text replaced, and its placeholder."""

    entities = cast(tuple[PlaceholderEntity, ...], outputs["group"])
    placeholder = ""
    for entity in entities:
        if any(place.start <= span.start and span.end <= place.end for place in entity.spans):
            placeholder = plain_words(
                "placeholder_label", entity.kind.value, {"number": entity.number}
            )
            break
    _line(
        env.stdout,
        plain_words(
            "privacy_added",
            "one" if places == 1 else None,
            {"places": places, "placeholder": placeholder},
        ),
    )


def _print_item(env: CliEnv, item: PrivacyItem) -> None:
    variants = " / ".join(screen_text(variant) for variant in item.variants)
    if env.stdout_is_terminal:
        variant = "one" if item.places == 1 else None
        text = plain_words(
            "privacy_row",
            variant,
            {
                "row": item.row,
                "placeholder": item.placeholder,
                "variants": variants,
                "places": item.places,
            },
        )
    else:
        variant = "hidden_one" if item.places == 1 else "hidden"
        text = plain_words(
            "privacy_row",
            variant,
            {
                "row": item.row,
                "placeholder": item.placeholder,
                "places": item.places,
            },
        )
    _line(env.stdout, text)


def save_key(env: CliEnv, engine: Engine, key: str) -> None:
    """Save one OpenRouter key in the secret store (Spec 8.3)."""

    typed = key.strip()
    if not typed:
        raise CommandRefused("key_empty", {})
    engine.opened.secrets.put_secret(OPENROUTER_KEY_ID, typed)


def saved_key_accepted(env: CliEnv, engine: Engine) -> bool | None:
    """Whether OpenRouter accepts the saved key; None with no key or no check."""

    key = stored_key(engine.opened)
    if key is None or env.check_key is None:
        return None
    return bool(env.check_key(key))


def set_key(env: CliEnv) -> ExitCode:
    """Ask for the OpenRouter key and save it in the secret store (Spec 8.3)."""

    typed = env.ask_key(plain_words("key_prompt", None, {}) + " ").strip()
    with open_engine(env) as engine, LogFaults(engine.logger):
        save_key(env, engine, typed)
    _line(env.stdout, plain_words("key_saved", None, {}))
    return ExitCode.OK


def check_saved_key(env: CliEnv) -> ExitCode:
    """Ask OpenRouter whether it accepts the saved key; print no account detail."""

    with open_engine(env) as engine, LogFaults(engine.logger):
        if stored_key(engine.opened) is None or env.check_key is None:
            raise CommandRefused("no_key", {})
        try:
            accepted = saved_key_accepted(env, engine)
        except ModelServiceError:
            raise CommandRefused("key_not_checked", {}) from None
    if not accepted:
        raise CommandRefused("key_rejected", {})
    _line(env.stdout, plain_words("key_ok", None, {}))
    return ExitCode.OK


def send(env: CliEnv, *, review_id: ReviewId) -> ExitCode:
    """Run a confirmed Draft and report its result."""

    with open_engine(env) as engine, LogFaults(engine.logger) as faults:
        faults.review_id = review_id
        row = engine.store.load_review(review_id)
        if row is None:
            raise ReviewNotFoundError({"review_id": review_id})
        prepare_send(env, engine, row)
        return run_sent(env, engine, row)


def resume(env: CliEnv, *, review_id: ReviewId) -> ExitCode:
    """Carry on a review that stopped, or retry one that failed."""

    with open_engine(env) as engine, LogFaults(engine.logger) as faults:
        faults.review_id = review_id
        row = engine.store.load_review(review_id)
        if row is None:
            raise ReviewNotFoundError({"review_id": review_id})
        if row.status not in (ReviewStatus.INTERRUPTED, ReviewStatus.FAILED):
            raise CommandRefused(
                "not_interrupted",
                {
                    "id": review_id,
                    "status": plain_words("status", row.status.value, {}),
                },
            )
        return run_sent(env, engine, row)


def sent_steps_for(env: CliEnv, engine: Engine, row: ReviewRow) -> Sequence[StepSpec]:
    """The steps of one sent review."""
    playbook = engine.store.load_playbook(row.playbook_id)
    if playbook is None:
        raise CommandRefused("pick_playbook", {"id": row.review_id})
    return sent_steps(
        source_name=row.name,
        reader=env.reader,
        detector=_detector_for(env, engine, row.review_id),
        extra=env.extra_steps,
        side_words=_side_words(playbook),
    )


def require_ai(env: CliEnv, engine: Engine) -> None:
    """Refuse, in words, when the AI service cannot be used."""

    no_client = engine.deps.ai_client is None
    no_saved_key = env.ai_client is None and stored_key(engine.opened) is None
    if no_client or no_saved_key:
        raise CommandRefused("no_key", {})


def ai_is_ready(env: CliEnv, engine: Engine) -> bool:
    """True when `require_ai` would let a call through."""

    try:
        require_ai(env, engine)
    except CommandRefused:
        return False
    return True


def _require_ai_client(env: CliEnv, engine: Engine, steps: Sequence[StepSpec]) -> None:
    """Refuse, in words, when a step needs the AI service and none can be used."""

    needs_ai = any(step.prompt_hash is not None for step in steps)
    if not needs_ai:
        return
    require_ai(env, engine)


def run_sent(env: CliEnv, engine: Engine, row: ReviewRow) -> ExitCode:
    steps = sent_steps_for(env, engine, row)
    _require_ai_client(env, engine, steps)
    check_steps(steps, engine.deps)
    engine.store.set_status(row.review_id, ReviewStatus.RUNNING, env.clock.now())
    flag = env.new_cancel_flag()
    with ctrl_c_cancels(flag, enabled=env.catch_ctrl_c):
        result = run_sent_review(
            row.review_id,
            steps,
            engine.deps,
            flag,
        )
    if result.status is ReviewStatus.READY_TO_CHECK:
        _line(env.stdout, plain_words("review_ready", None, {"id": row.review_id}))
        code = ExitCode.OK
    else:
        error = result.error
        if error is None:
            raise ValueError("a run that is not ready has an error")
        index = result.index or 0
        context = error.context if isinstance(error, ClauseTracerError) else {}
        code = report_error(
            error,
            stream=env.stderr,
            logger=engine.logger,
            version=__version__,
            values={**context, "id": row.review_id, "n": context.get("page", index)},
            review_id=row.review_id,
            step=result.step,
        )
    run_auto_delete(engine.store, engine.settings, env.clock, engine.logger)
    return code


def list_reviews(env: CliEnv) -> ExitCode:
    """Print one line per review, and change nothing."""

    with open_engine(env) as engine, LogFaults(engine.logger):
        review_ids = engine.store.list_reviews()
        if not review_ids:
            _line(env.stdout, plain_words("list_empty", None, {}))
            return ExitCode.OK
        for review_id in review_ids:
            try:
                row = engine.store.load_review(review_id)
            except StorageCorruptError as error:
                if error.context.get("part") == "database":
                    raise
                _line(
                    env.stdout,
                    plain_words("list_row", "damaged", {"id": review_id}),
                )
                continue
            if row is None:
                continue
            _print_row(env, row)
    return ExitCode.OK


def _print_row(env: CliEnv, row: ReviewRow) -> None:
    status = plain_words("status", row.status.value, {})
    date = row.last_change.astimezone(UTC).date().isoformat()
    if env.stdout_is_terminal:
        text = plain_words(
            "list_row",
            None,
            {
                "id": row.review_id,
                "name": screen_text(row.name),
                "status": status,
                "date": date,
            },
        )
    else:
        text = plain_words(
            "list_row",
            "hidden",
            {"id": row.review_id, "status": status, "date": date},
        )
    _line(env.stdout, text)
