"""The commands of the command line (S6-M5-T8 and later).

Each command checks what it can before the engine opens, then works inside
`open_engine`, and returns an `ExitCode`. No contract text and no real
name is printed.
"""

import contextlib
import dataclasses
import logging
import unicodedata
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import TextIO, cast

from clause_tracer import __version__
from clause_tracer.adapters.storage.codec import encode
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
    ClauseTracerError,
    CostTotal,
    Document,
    Doubt,
    InputTooLargeError,
    ModelServiceError,
    PiiDetector,
    PlaceholderEntity,
    Playbook,
    PlaybookFormatError,
    PlaybookId,
    PrivacyMode,
    RawKind,
    RawRecord,
    ReviewId,
    ReviewNotFoundError,
    ReviewRow,
    ReviewStatus,
    ReviewStore,
    StorageCorruptError,
    UnreadableFileError,
)
from clause_tracer.ingest.limits import MAX_FILE_BYTES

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
        for warning in document.warnings:
            values = {"n": warning.page} if warning.page is not None else {}
            _line(env.stderr, message_line(warning.code, None, values))

        flag = env.new_cancel_flag()
        with ctrl_c_cancels(flag, enabled=env.catch_ctrl_c):
            outputs = run_steps(
                review_id,
                draft_steps(
                    source_name=name,
                    reader=env.reader,
                    detector=_detector_for(env, engine, review_id),
                    already_read=document,
                ),
                engine.deps,
                flag,
            )

    _line(
        env.stdout,
        plain_words(
            "draft_saved",
            None,
            {
                "id": review_id,
                "clauses": len(outputs["split"]),  # type: ignore[arg-type]
                "items": len(outputs["group"]),  # type: ignore[arg-type]
                "warnings": len(document.warnings),
            },
        ),
    )
    _line(env.stdout, plain_words("next_privacy", None, {"id": review_id}))
    return ExitCode.OK


def _line(stream: TextIO, text: str) -> None:
    stream.write(text + "\n")
    stream.flush()


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class PrivacyItem:
    """One placeholder in the privacy list of a Draft."""

    row: int
    placeholder: str
    variants: tuple[str, ...]
    places: int
    doubt: Doubt | None


def privacy_items(
    document: Document, entities: Sequence[PlaceholderEntity]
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
        items.append(
            PrivacyItem(
                row=row,
                placeholder=plain_words(
                    "placeholder_label", entity.kind.value, {"number": entity.number}
                ),
                variants=tuple(variants),
                places=len(entity.spans),
                doubt=None,
            )
        )
    return tuple(items)


def privacy(
    env: CliEnv,
    *,
    review_id: ReviewId,
    confirm: bool,
    private_mode: PrivacyMode | None = None,
) -> ExitCode:
    """Show the privacy list of a Draft, confirm it, or set its private mode (Spec 8.2)."""

    with open_engine(env) as engine, LogFaults(engine.logger) as faults:
        faults.review_id = review_id
        row = engine.store.load_review(review_id)
        if row is None:
            raise ReviewNotFoundError({"review_id": review_id})
        if row.status is not ReviewStatus.DRAFT:
            raise CommandRefused(
                "not_a_draft",
                {
                    "id": review_id,
                    "status": plain_words("status", row.status.value, {}),
                },
            )
        if private_mode is not None:
            _set_private_mode(env, engine, review_id, private_mode)
            return ExitCode.OK
        flag = env.new_cancel_flag()
        with ctrl_c_cancels(flag, enabled=env.catch_ctrl_c):
            outputs = run_steps(
                review_id,
                draft_steps(
                    source_name=row.name,
                    reader=env.reader,
                    detector=_detector_for(env, engine, review_id),
                ),
                engine.deps,
                flag,
            )
        now = env.clock.now()
        if confirm:
            _confirm_privacy(engine.store, review_id, outputs["group"], now)
            _line(env.stdout, plain_words("privacy_confirmed", None, {"id": review_id}))
            return ExitCode.OK

        document = cast(Document, outputs["read"])
        entities = cast(tuple[PlaceholderEntity, ...], outputs["group"])
        items = privacy_items(document, entities)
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
        _line(env.stdout, plain_words("privacy_caution", None, {}))
        _line(env.stdout, plain_words("next_confirm", None, {"id": review_id}))
    return ExitCode.OK


def _set_private_mode(env: CliEnv, engine: Engine, review_id: ReviewId, mode: PrivacyMode) -> None:
    """Turn private mode on at once, or off after one question that asks for "yes"."""

    if mode is PrivacyMode.OFF:
        asked = env.ask_yes_no(plain_words("private_off_ask", None, {}) + " ")
        if not asked:
            mode = PrivacyMode.ON
    engine.store.set_privacy_mode(review_id, mode, env.clock.now())
    key = "private_is_on" if mode is PrivacyMode.ON else "private_is_off"
    _line(env.stdout, plain_words(key, None, {"id": review_id}))


def _confirm_privacy(store: ReviewStore, review_id: ReviewId, group: object, now: datetime) -> None:
    payload = encode(group)
    saved = store.load_raw(review_id, RawKind.CONFIRMED_PLACEHOLDERS)
    if any(record.payload == payload for record in saved):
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


def set_key(env: CliEnv) -> ExitCode:
    """Ask for the OpenRouter key and save it in the secret store (Spec 8.3)."""

    typed = env.ask_key(plain_words("key_prompt", None, {}) + " ").strip()
    if not typed:
        raise CommandRefused("key_empty", {})
    with open_engine(env) as engine, LogFaults(engine.logger):
        engine.opened.secrets.put_secret(OPENROUTER_KEY_ID, typed)
    _line(env.stdout, plain_words("key_saved", None, {}))
    return ExitCode.OK


def check_saved_key(env: CliEnv) -> ExitCode:
    """Ask OpenRouter whether it accepts the saved key; print no account detail."""

    with open_engine(env) as engine, LogFaults(engine.logger):
        key = stored_key(engine.opened)
    if key is None or env.check_key is None:
        raise CommandRefused("no_key", {})
    try:
        accepted = env.check_key(key)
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
        playbook = engine.store.load_playbook(row.playbook_id)
        if playbook is None:
            raise CommandRefused("pick_playbook", {"id": review_id})
        if not engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT):
            engine.store.save_raw(
                RawRecord(
                    record_id=new_record_id(),
                    schema_version=1,
                    review_id=review_id,
                    kind=RawKind.PLAYBOOK_SNAPSHOT,
                    payload=encode(playbook),
                    saved_at=env.clock.now(),
                )
            )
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
    return sent_steps(
        source_name=row.name,
        reader=env.reader,
        detector=_detector_for(env, engine, row.review_id),
        extra=env.extra_steps,
    )


def _require_ai_client(env: CliEnv, engine: Engine, steps: Sequence[StepSpec]) -> None:
    """Refuse, in words, when a step needs the AI service and none can be used."""

    needs_ai = any(step.prompt_hash is not None for step in steps)
    if not needs_ai:
        return
    if engine.deps.ai_client is None:
        raise CommandRefused("sending_closed", {})
    if env.ai_client is None and stored_key(engine.opened) is None:
        raise CommandRefused("no_key", {})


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
        _print_cost(env, row.review_id, result.cost)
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


def _print_cost(env: CliEnv, review_id: ReviewId, cost: CostTotal | None) -> None:
    """Print what the review cost, from the saved replies; print nothing without a price."""

    if cost is None or (cost.known_usd == 0 and cost.unpriced_calls == 0):
        return
    values: dict[str, str | int] = {
        "id": review_id,
        "cost": f"{cost.known_usd:.4f}",
        "calls": cost.unpriced_calls,
    }
    variant = "unpriced" if cost.unpriced_calls else None
    _line(env.stdout, plain_words("review_cost", variant, values))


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
