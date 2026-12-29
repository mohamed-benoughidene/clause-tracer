"""The engine session of the window, in this process (S12D-M4-T2).

Input:   the command environment, and the source of a passphrase.
Output:  `EngineLink`: one open session. `request` gives the result of one request,
         `next_event` the next event of a run, and `close` ends the session.
Raises:  `EngineRefused` with the code of the engine when a request fails.
Effects: starts the threads of one `Session`, which opens the store of the env.

The requests and the answers are the same lines as between the window and the engine
(system design 6.1). They go through a pipe of this process, not through a child process.
"""

import io
import itertools
import json
import os
import queue
import threading
from collections.abc import Callable, Collection, Mapping
from typing import BinaryIO, cast

from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.methods import METHODS
from clause_tracer.cli.serve.session import Session
from clause_tracer.cli.serve.wire import encode_line

GONE = "engine_gone"
# A wait ends often, so that Ctrl+C is seen on every system. It is never a limit of the run.
_LOOK_SECONDS = 0.2
_CLOSE_SECONDS = 30.0


class EngineRefused(Exception):
    """The engine answered with an error, or it is gone. `code` says which."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class _Lines(io.RawIOBase):
    """The writer of the channel: each whole line goes to one function."""

    def __init__(self, take: Callable[[bytes], None]) -> None:
        super().__init__()
        self._take = take

    def writable(self) -> bool:
        return True

    def write(self, data: object) -> int:
        line = bytes(cast(bytes, data))
        self._take(line)
        return len(line)


class EngineLink:
    """One engine session, opened with `hello` like the window does."""

    def __init__(self, env: CliEnv, passphrase: Callable[[str], str]) -> None:
        self._passphrase = passphrase
        self._ids = itertools.count(1)
        self._answers: dict[str, queue.Queue[dict[str, object]]] = {}
        self._events: queue.Queue[dict[str, object]] = queue.Queue()
        read_end, write_end = os.pipe()
        self._reader = os.fdopen(read_end, "rb")
        self._writer = os.fdopen(write_end, "wb")
        self._write_lock = threading.Lock()
        channel = Channel(cast(BinaryIO, _Lines(self._take)))
        session = Session(env=env, channel=channel, methods=METHODS)
        self._thread = threading.Thread(target=session.run, args=(self._reader,), daemon=True)
        self._thread.start()

    def request(self, method: str, params: Mapping[str, object]) -> dict[str, object]:
        """Send one request and wait for its answer."""

        request_id = f"t{next(self._ids)}"
        waiting: queue.Queue[dict[str, object]] = queue.Queue()
        self._answers[request_id] = waiting
        self._send({"type": "request", "id": request_id, "method": method, "params": dict(params)})
        answer = self._wait(waiting)
        if answer["type"] == "error":
            error = answer["error"]
            raise EngineRefused(str(error["code"]) if isinstance(error, dict) else GONE)
        return cast(dict[str, object], answer["result"])

    def next_event(self, names: Collection[str]) -> dict[str, object]:
        """Wait for the next event with one of these names."""

        while True:
            event = self._wait(self._events)
            if event.get("event") in names:
                return event

    def close(self) -> bool:
        """End the session, as the window does. True when it ended."""

        if not self._writer.closed:
            self._writer.close()
        self._thread.join(timeout=_CLOSE_SECONDS)
        return not self._thread.is_alive()

    def _wait(self, source: "queue.Queue[dict[str, object]]") -> dict[str, object]:
        while True:
            is_over = not self._thread.is_alive()
            try:
                return source.get(timeout=_LOOK_SECONDS)
            except queue.Empty:
                if is_over:
                    raise EngineRefused(GONE) from None

    def _send(self, message: Mapping[str, object]) -> None:
        try:
            with self._write_lock:
                self._writer.write(encode_line(message))
                self._writer.flush()
        except (OSError, ValueError):
            raise EngineRefused(GONE) from None

    def _take(self, line: bytes) -> None:
        """Give one line of the engine to the one that waits for it."""

        message = json.loads(line)
        kind = message["type"]
        if kind == "event":
            self._events.put(message)
        elif kind == "ask":
            self._answer_ask(message)
        else:
            waiting = self._answers.pop(str(message["id"]), None)
            if waiting is not None:
                waiting.put(message)

    def _answer_ask(self, ask: Mapping[str, object]) -> None:
        """The store may need its passphrase again. Every other question gets a no."""

        is_passphrase = ask["ask"] == "passphrase"
        result: dict[str, object] = (
            {"passphrase": self._passphrase("")} if is_passphrase else {"yes": False}
        )
        self._send({"type": "answer", "id": ask["id"], "result": result})
