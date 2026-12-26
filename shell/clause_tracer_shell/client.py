"""The engine client: one child process, its lines, its events and its asks.

Input:   the command that starts the engine, and an optional ask handler.
Output:  `EngineClient` sends requests and reads replies, events and asks.
Raises:  `EngineError` with a code and a context.
Effects: starts one child process, and reads and writes its pipes.
"""

import contextlib
import subprocess
import threading
import time
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from typing import Final

from clause_tracer_shell.job import end_with_this_program
from clause_tracer_shell.wire import (
    MAX_LINE_BYTES,
    Incoming,
    ProtocolFault,
    encode_answer,
    encode_request,
    parse_incoming,
)

BUFFER_SIZE: Final = 2_000
KILL_SECONDS: Final = 5.0
# `hello` may wait for a passphrase that the user types, so it waits longer than a call.
HELLO_SECONDS: Final = 600.0
# A request waits this long for its answer.
REQUEST_SECONDS: Final = 120.0
# A rewrite waits longer: one call to the AI service may read for 120 seconds, and a try after
# that may wait too (S12D-M2-T6).
REWRITE_SECONDS: Final = 600.0

AskHandler = Callable[[str, Mapping[str, object]], Mapping[str, object]]


class EngineError(Exception):
    """A refusal or a failure of the engine."""

    def __init__(self, code: str | int, context: Mapping[str, object]) -> None:
        super().__init__(code)
        self.code = code
        self.context = dict(context)


class _Waiter:
    """One request that waits for its response."""

    def __init__(self) -> None:
        self.done = threading.Event()
        self.result: Mapping[str, object] | None = None
        self.error: EngineError | None = None


def _seq(event: Mapping[str, object]) -> int:
    value = event.get("seq")
    return value if isinstance(value, int) else 0


def _error_of(body: Mapping[str, object]) -> EngineError:
    error = body.get("error")
    if not isinstance(error, Mapping):
        return EngineError("engine_gone", {})
    raw_code = error.get("code")
    code: str | int = raw_code if isinstance(raw_code, (str, int)) else "engine_gone"
    raw_context = error.get("context")
    context: Mapping[str, object] = raw_context if isinstance(raw_context, Mapping) else {}
    return EngineError(code, context)


class EngineClient:
    """One engine in a child process, reached over its pipes."""

    def __init__(
        self,
        command: Sequence[str],
        env: Mapping[str, str] | None = None,
        on_ask: AskHandler | None = None,
    ) -> None:
        self._command = tuple(command)
        self._env = env
        self._on_ask = on_ask
        self._process: subprocess.Popen[bytes] | None = None
        self._reader: threading.Thread | None = None
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._condition = threading.Condition()
        self._job: int | None = None
        self._next_id = 0
        self._waiters: dict[str, _Waiter] = {}
        self._buffer: deque[dict[str, object]] = deque(maxlen=BUFFER_SIZE)
        self._next_seq = 0
        self._gone = False
        self._hello: Mapping[str, object] = {}
        self._hello_waiter: tuple[str, _Waiter] | None = None

    def start(self, app_version: str) -> Mapping[str, object]:
        """Start the engine, say hello and return the result."""
        self.start_begin(app_version)
        return self.start_finish()

    def start_begin(self, app_version: str) -> None:
        """Start the engine and send `hello` as its first request, without waiting for the answer.

        The engine may ask for a passphrase before it answers, so the window must be able to
        open first. Requests that the page sends after this call wait behind `hello`.
        """
        if self._process is not None:
            raise RuntimeError("the engine is already started")
        env = dict(self._env) if self._env is not None else None
        self._process = subprocess.Popen(
            list(self._command),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
        )
        # Kept until this program ends: Windows ends the engine when the handle closes.
        self._job = end_with_this_program(self._process)
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()
        self._hello_waiter = self._send("hello", {"app_version": app_version})

    def start_finish(self) -> Mapping[str, object]:
        """Wait for the answer to `hello` that `start_begin` sent, and return it."""
        pending = self._hello_waiter
        if pending is None:
            raise RuntimeError("the engine was not started")
        request_id, waiter = pending
        try:
            result = self._wait(request_id, waiter, "hello", HELLO_SECONDS)
        except EngineError as error:
            if error.code == -32001:
                raise EngineError(-32001, {}) from None
            raise
        self._hello = result
        return result

    def call(
        self,
        method: str,
        params: Mapping[str, object],
        timeout: float = REQUEST_SECONDS,
    ) -> Mapping[str, object]:
        """Send one request and return its result."""
        request_id, waiter = self._send(method, params)
        return self._wait(request_id, waiter, method, timeout)

    def _send(self, method: str, params: Mapping[str, object]) -> tuple[str, _Waiter]:
        with self._condition:
            gone = self._gone
            with self._lock:
                if gone or self._process is None or self._process.poll() is not None:
                    raise EngineError("engine_gone", {})
                self._next_id += 1
                request_id = f"c{self._next_id}"
                waiter = _Waiter()
                self._waiters[request_id] = waiter
        with self._write_lock:
            self._write(encode_request(request_id, method, params))
        return request_id, waiter

    def _wait(
        self, request_id: str, waiter: _Waiter, method: str, timeout: float
    ) -> Mapping[str, object]:
        if not waiter.done.wait(timeout):
            with self._lock:
                self._waiters.pop(request_id, None)
            raise EngineError("timeout", {"method": method})
        with self._lock:
            self._waiters.pop(request_id, None)
        if waiter.error is not None:
            raise waiter.error
        return waiter.result if waiter.result is not None else {}

    def events_after(self, after: int, timeout: float) -> tuple[list[Mapping[str, object]], int]:
        """Wait for an event newer than `after`, then return the buffer after it."""
        deadline = time.monotonic() + timeout
        with self._condition:
            while not self._gone and not self._has_after(after):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return [], after
                self._condition.wait(remaining)
            events: list[Mapping[str, object]] = [
                dict(event) for event in self._buffer if _seq(event) > after
            ]
            return events, self._next_seq

    def position(self) -> int:
        """The highest event number so far."""
        with self._condition:
            return self._next_seq

    def post_local(self, event: Mapping[str, object]) -> int:
        """Put a shell-made event in the buffer, as if the engine sent it; return its number."""
        with self._condition:
            self._add_event_locked(event)
            self._condition.notify_all()
            return self._next_seq

    def close(self, grace: float = 10.0) -> int:
        """Close the input, then stop the engine if it does not end in time."""
        process = self._process
        if process is None:
            return 0
        if process.stdin is not None:
            with contextlib.suppress(OSError):
                process.stdin.close()
        try:
            return process.wait(timeout=grace)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                return process.wait(timeout=KILL_SECONDS)
            except subprocess.TimeoutExpired:
                process.kill()
                return process.wait()

    @property
    def alive(self) -> bool:
        process = self._process
        return process is not None and process.poll() is None

    @property
    def hello_result(self) -> Mapping[str, object]:
        return self._hello

    def _write(self, line: bytes) -> None:
        """Write one line; the caller holds `_write_lock`."""
        process = self._process
        if process is None or process.stdin is None:
            raise EngineError("engine_gone", {})
        try:
            process.stdin.write(line)
            process.stdin.flush()
        except (OSError, ValueError):
            raise EngineError("engine_gone", {}) from None

    def _has_after(self, after: int) -> bool:
        return any(_seq(event) > after for event in self._buffer)

    def _add_event_locked(self, body: Mapping[str, object]) -> None:
        self._next_seq += 1
        event = dict(body)
        event["seq"] = self._next_seq
        self._buffer.append(event)

    def _add_event(self, body: Mapping[str, object]) -> None:
        with self._condition:
            self._add_event_locked(body)
            self._condition.notify_all()

    def _engine_gone(self) -> None:
        with self._condition:
            if self._gone:
                return
            self._gone = True
            self._add_event_locked({"event": "engine_gone"})
            self._condition.notify_all()
        with self._lock:
            for waiter in self._waiters.values():
                if not waiter.done.is_set():
                    waiter.error = EngineError("engine_gone", {})
                    waiter.done.set()

    def _deliver(self, incoming: Incoming) -> None:
        body = incoming.body
        if incoming.kind == "error":
            error = _error_of(body)
            request_id = body.get("id")
            with self._lock:
                if request_id is None:
                    waiters = list(self._waiters.values())
                else:
                    one = self._waiters.get(request_id) if isinstance(request_id, str) else None
                    waiters = [one] if one is not None else []
                for waiting in waiters:
                    waiting.error = error
                    waiting.done.set()
            return
        request_id = body.get("id")
        if not isinstance(request_id, str):
            return
        with self._lock:
            waiter = self._waiters.get(request_id)
            if waiter is None:
                return
            result = body.get("result")
            waiter.result = result if isinstance(result, Mapping) else {}
            waiter.done.set()

    def _answer_ask(self, ask_id: str, kind: str, body: Mapping[str, object]) -> None:
        handler = self._on_ask
        if handler is None:
            result: Mapping[str, object] = {"cancelled": True}
        else:
            try:
                result = handler(kind, body)
            except Exception:
                result = {"cancelled": True}
        with self._write_lock, contextlib.suppress(EngineError):
            self._write(encode_answer(ask_id, result))

    def _start_ask(self, body: Mapping[str, object]) -> None:
        ask_id = body.get("id")
        kind = body.get("ask")
        if not isinstance(ask_id, str) or not isinstance(kind, str):
            return
        ask_body = body.get("body")
        thread = threading.Thread(
            target=self._answer_ask,
            args=(ask_id, kind, ask_body if isinstance(ask_body, Mapping) else {}),
            daemon=True,
        )
        thread.start()

    def _read_loop(self) -> None:
        process = self._process
        if process is None or process.stdout is None:
            self._engine_gone()
            return
        stdout = process.stdout
        while True:
            line = stdout.readline(MAX_LINE_BYTES + 2)
            if not line or not line.endswith(b"\n"):
                self._engine_gone()
                return
            try:
                incoming = parse_incoming(line)
            except ProtocolFault:
                self._engine_gone()
                return
            if incoming.kind == "event":
                self._add_event(incoming.body)
            elif incoming.kind == "ask":
                self._start_ask(incoming.body)
            else:
                self._deliver(incoming)
