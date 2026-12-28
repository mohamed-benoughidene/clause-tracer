"""The session loop of the engine protocol (S12A-M2-T7).

Input:   the binary reader of the protocol, a channel and the handlers.
Output:  the exit code of the session.
Effects: reads lines, starts the engine, writes response and error lines,
         and asks the window for what the engine needs.
"""

import dataclasses
import os
import queue
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, TextIO

from clause_tracer import __version__
from clause_tracer.adapters.storage import DATABASE_FILE
from clause_tracer.cli.engine import AutoDeleted, Engine, open_engine, run_auto_delete
from clause_tracer.cli.env import CancelSwitch, CliEnv
from clause_tracer.cli.erase import tidy
from clause_tracer.cli.events import ReviewReady
from clause_tracer.cli.exit_codes import ExitCode, exit_code_for
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.errors import ReviewRunning, error_body
from clause_tracer.cli.serve.runs import RUN_JOIN_SECONDS, failed_event
from clause_tracer.cli.serve.streams import read_line
from clause_tracer.cli.serve.threads import thread_engine
from clause_tracer.cli.serve.wire import (
    FRAMING_BAD_MESSAGE,
    FRAMING_BAD_PARAMS,
    FRAMING_UNKNOWN_METHOD,
    FRAMING_VERSION,
    PROTOCOL_VERSION,
    Answer,
    Fault,
    Request,
    parse_line,
)
from clause_tracer.cli.settings_file import load_settings
from clause_tracer.cli.words import plain_words
from clause_tracer.core import (
    ConfigError,
    MessageState,
    NewClause,
    ReviewId,
    ReviewStatus,
    Suggestion,
)

Handler = Callable[["Context", Mapping[str, object]], Mapping[str, object]]

AUTO_DELETE_SECONDS = 3600


@dataclass(frozen=True, slots=True, kw_only=True)
class Context:
    """What one handler gets: the engine of its thread, the env, the channel."""

    engine: Engine
    env: CliEnv
    channel: Channel
    session: "Session"


class Session:
    """One engine session: a reader thread, and a main thread for requests."""

    def __init__(
        self,
        env: CliEnv,
        channel: Channel,
        methods: Mapping[str, Handler],
        auto_delete_seconds: float = AUTO_DELETE_SECONDS,
    ) -> None:
        self.env = env
        self.channel = channel
        self.methods = methods
        self.auto_delete_seconds = auto_delete_seconds
        self.run_thread: threading.Thread | None = None
        self.run_review: ReviewId | None = None
        self.run_flag: CancelSwitch | None = None
        self.request_flag: CancelSwitch | None = None
        self.request_review: ReviewId | None = None
        self.pending_message: MessageState | None = None
        self.pending_suggestion: Suggestion | None = None
        self.pending_new_clause: NewClause | None = None
        self.engine: Engine | None = None
        # True once everything is deleted: the store is closed, so no request can follow.
        self.erased = False
        # What auto-delete removed since the user last dismissed the notice of Home.
        self.auto_deleted: AutoDeleted | None = None
        self._auto_deleted_lock = threading.Lock()
        self._run_lock = threading.Lock()
        self.exit_code = ExitCode.OK
        self._queue: queue.Queue[Request | None] = queue.Queue()

    def run(self, reader: BinaryIO) -> int:
        """Read lines, open the engine after hello, and answer until the end."""

        threading.Thread(target=self._read, args=(reader,), daemon=True).start()
        first = self._queue.get()
        if first is None:
            return int(self.exit_code)
        if first.method != "hello":
            self.channel.fail(
                first.id,
                error_body(Fault(FRAMING_BAD_MESSAGE, {"reason": "hello_first"})),
            )
            return int(ExitCode.USAGE)

        try:
            data_dir = Path(load_settings(self.env.settings_path).data_dir)
            store_was_there = (data_dir / DATABASE_FILE).exists()
            with open_engine(self._env_with_asks()) as engine:
                self.engine = engine
                self.note_auto_deleted(engine.deleted_at_start)
                self.channel.respond(
                    first.id,
                    {
                        "protocol_version": PROTOCOL_VERSION,
                        "app_version": __version__,
                        "store": "ready" if store_was_there else "created",
                    },
                )
                self._serve_requests()
            if self.erased:
                tidy(data_dir)
        except Exception as error:
            self.channel.fail(first.id, error_body(error))
            return int(exit_code_for(error))
        finally:
            self.cancel_running()
            thread = self.run_thread
            if thread is not None:
                thread.join(timeout=10)
        return int(self.exit_code)

    def _serve_requests(self) -> None:
        while not self.erased:
            try:
                request = self._queue.get(timeout=self.auto_delete_seconds)
            except queue.Empty:
                self._auto_delete()
                continue
            if request is None:
                return
            engine = self.engine
            if engine is None:
                raise RuntimeError("the engine is not open")
            handler = self.methods.get(request.method)
            if handler is None:
                self.channel.fail(
                    request.id,
                    error_body(
                        Fault(
                            FRAMING_UNKNOWN_METHOD,
                            {"method": request.method[:40]},
                        )
                    ),
                )
                continue
            context = Context(engine=engine, env=self.env, channel=self.channel, session=self)
            try:
                result = handler(context, request.params)
            except Exception as error:
                body = error_body(error)
                self.channel.fail(request.id, body)
                if body["code"] == "internal":
                    engine.logger.exception("request failed")
                continue
            try:
                self.channel.respond(request.id, result)
            except ValueError:
                self.channel.fail(request.id, {"code": "response_too_large", "context": {}})

    def _auto_delete(self) -> None:
        """Delete what is due while no request arrives, and tell the window."""

        engine = self.engine
        if engine is None:
            return
        deleted = self.delete_what_is_due(engine)
        if deleted.count:
            self.channel.send({"type": "event", "event": "auto_deleted", "count": deleted.count})

    def delete_what_is_due(self, engine: Engine) -> AutoDeleted:
        """Apply auto-delete with the days in force now, and count it for the notice of Home.

        The days apply now (I13), so the saved value is read, not the one of `engine`: a run
        keeps the settings of its start, and its end would write the old number back.
        """

        try:
            days = load_settings(self.env.settings_path).auto_delete_days
        except ConfigError:
            days = engine.settings.auto_delete_days
        settings = dataclasses.replace(engine.settings, auto_delete_days=days)
        deleted = run_auto_delete(engine.store, settings, self.env.clock, engine.logger)
        self.note_auto_deleted(deleted)
        return deleted

    def note_auto_deleted(self, deleted: AutoDeleted) -> None:
        """Add to the count for the notice of Home. The run thread calls this too."""

        if deleted.count == 0:
            return
        with self._auto_deleted_lock:
            before = self.auto_deleted.count if self.auto_deleted is not None else 0
            self.auto_deleted = AutoDeleted(count=before + deleted.count, days=deleted.days)

    def dismiss_auto_deleted(self) -> None:
        """Forget the count: the user dismissed the notice."""

        with self._auto_deleted_lock:
            self.auto_deleted = None

    def _read(self, reader: BinaryIO) -> None:
        while True:
            line = read_line(reader)
            if line is None:
                break
            try:
                message = parse_line(line)
            except Fault as fault:
                self.channel.fail(fault.request_id, error_body(fault))
                if fault.code == FRAMING_VERSION:
                    self.exit_code = ExitCode.USAGE
                    self._queue.put(None)
                    self.cancel_running()
                    self.channel.close()
                    return
                continue
            if isinstance(message, Answer):
                if not self.channel.deliver(message):
                    self.channel.fail(
                        message.id,
                        error_body(
                            Fault(
                                FRAMING_BAD_MESSAGE,
                                {"reason": "unknown_ask"},
                                request_id=message.id,
                            )
                        ),
                    )
                continue
            if message.method == "cancel":
                self.channel.respond(message.id, self.cancel(message.params))
                continue
            self._queue.put(message)
        self._queue.put(None)
        self.cancel_running()
        self.channel.close()

    def _env_with_asks(self) -> CliEnv:
        pending_second: str | None = None

        def ask_passphrase(prompt: str) -> str:
            nonlocal pending_second
            new_prompt = plain_words("passphrase_new", None, {})
            again_prompt = plain_words("passphrase_again", None, {})
            if prompt.startswith(new_prompt):
                result = self.channel.ask("new_passphrase", {})
                first = result.get("first")
                second = result.get("second")
                if not isinstance(first, str) or not isinstance(second, str):
                    raise Fault(FRAMING_BAD_PARAMS, {})
                pending_second = second
                return first
            if prompt.startswith(again_prompt):
                if pending_second is None:
                    raise Fault(FRAMING_BAD_PARAMS, {"field": "second"})
                return pending_second
            result = self.channel.ask("passphrase", {})
            value = result.get("passphrase")
            if not isinstance(value, str):
                raise Fault(FRAMING_BAD_PARAMS, {})
            return value

        def ask_yes_no(text: str) -> bool:
            result = self.channel.ask("yes_no", {"text": text})
            return bool(result["yes"])

        return dataclasses.replace(
            self.env,
            ask_passphrase=ask_passphrase,
            ask_key=ask_passphrase,
            ask_yes_no=ask_yes_no,
            event_sink=self.channel.emit,
            stderr=_nowhere(),
            stdout=_nowhere(),
        )

    def cancel(self, params: Mapping[str, object]) -> Mapping[str, object]:
        """Set the flag of the running review, when this request names it."""

        review_id = params.get("review_id")
        if self.request_flag is not None and review_id == self.request_review:
            self.request_flag.set()
            return {"cancelling": True}
        if self.run_flag is None or self.run_review is None or review_id != self.run_review:
            return {"cancelling": False}
        self.run_flag.set()
        return {"cancelling": True}

    def cancel_running(self) -> None:
        """Ask the running review to stop, and wait for its thread."""

        with self._run_lock:
            flag = self.run_flag
            thread = self.run_thread
        if flag is not None:
            flag.set()
        if thread is not None:
            thread.join(timeout=RUN_JOIN_SECONDS)

    def start_run(
        self,
        review_id: ReviewId,
        work: Callable[[Engine, CancelSwitch], ReviewStatus],
    ) -> None:
        """Start one review run in its own thread, or refuse a second one."""

        with self._run_lock:
            if self.run_thread is not None and self.run_thread.is_alive():
                assert self.run_review is not None
                raise ReviewRunning(self.run_review)
            base = self.engine
            if base is None:
                raise RuntimeError("the engine is not open")
            flag = self.env.new_cancel_flag()
            run_thread = threading.Thread(
                target=self._run_one,
                args=(base, review_id, work, flag),
                daemon=True,
            )
            self.run_review = review_id
            self.run_flag = flag
            self.run_thread = run_thread
        run_thread.start()

    def _run_one(
        self,
        base: Engine,
        review_id: ReviewId,
        work: Callable[[Engine, CancelSwitch], ReviewStatus],
        flag: CancelSwitch,
    ) -> None:
        """The run thread: its own store connection, one final event, cleared state."""

        run_env = dataclasses.replace(self.env, event_sink=self.channel.emit)
        try:
            with thread_engine(base, run_env) as engine:
                try:
                    status = work(engine, flag)
                except Exception as error:
                    base.logger.exception("run failed")
                    row = engine.store.load_review(review_id)
                    if row is not None and row.status is ReviewStatus.RUNNING:
                        engine.store.set_status(review_id, ReviewStatus.FAILED, run_env.clock.now())
                    self.channel.emit(failed_event(review_id, error))
                    return
            if status is ReviewStatus.READY_TO_CHECK:
                self.channel.emit(ReviewReady(review_id=review_id))
        finally:
            with self._run_lock:
                self.run_review = None
                self.run_flag = None
                self.run_thread = None


def _nowhere() -> TextIO:
    return open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
