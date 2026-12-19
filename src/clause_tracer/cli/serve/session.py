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
from clause_tracer.cli.engine import Engine, open_engine
from clause_tracer.cli.env import CancelSwitch, CliEnv
from clause_tracer.cli.exit_codes import ExitCode, exit_code_for
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.errors import error_body
from clause_tracer.cli.serve.streams import read_line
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
from clause_tracer.core import ReviewId

Handler = Callable[["Context", Mapping[str, object]], Mapping[str, object]]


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
    ) -> None:
        self.env = env
        self.channel = channel
        self.methods = methods
        self.run_thread: threading.Thread | None = None
        self.run_review: ReviewId | None = None
        self.run_flag: CancelSwitch | None = None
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
                self.channel.respond(
                    first.id,
                    {
                        "protocol_version": PROTOCOL_VERSION,
                        "app_version": __version__,
                        "store": "ready" if store_was_there else "created",
                    },
                )
                self._serve_requests(engine)
        except Exception as error:
            self.channel.fail(first.id, error_body(error))
            return int(exit_code_for(error))
        finally:
            self.cancel_running()
            thread = self.run_thread
            if thread is not None:
                thread.join(timeout=10)
        return int(self.exit_code)

    def _serve_requests(self, engine: Engine) -> None:
        while True:
            request = self._queue.get()
            if request is None:
                return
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

        if (
            self.run_flag is None
            or self.run_review is None
            or params.get("review_id") != self.run_review
        ):
            return {"cancelling": False}
        self.run_flag.set()
        return {"cancelling": True}

    def cancel_running(self) -> None:
        """Ask the running review to stop, if one runs."""

        flag = self.run_flag
        if flag is not None:
            flag.set()


def _nowhere() -> TextIO:
    return open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
