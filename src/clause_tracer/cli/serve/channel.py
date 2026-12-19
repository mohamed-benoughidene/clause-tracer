"""The channel: one lock for whole lines, and one answer to each ask.

Input:   the binary writer of the protocol.
Output:  response, error and event lines; and the result of an ask.
Effects: writes and flushes lines. It never logs the result of an ask.
"""

import contextlib
import queue
import threading
from collections.abc import Mapping
from typing import BinaryIO

from clause_tracer.cli.events import Event
from clause_tracer.cli.serve.events_out import serve_event
from clause_tracer.cli.serve.wire import Answer, encode_line
from clause_tracer.core import ReviewCancelled

_CLOSED = object()


class Channel:
    """The protocol writer, with the ask ids and the waiting answers."""

    def __init__(self, writer: BinaryIO) -> None:
        self._writer = writer
        self._lock = threading.Lock()
        self._waiting: dict[str, queue.Queue[object]] = {}
        self._next_ask = 1
        self.closed = False

    def send(self, message: Mapping[str, object]) -> None:
        """Write one line and flush it; a closed pipe marks the channel closed."""

        with self._lock:
            try:
                self._writer.write(encode_line(message))
                self._writer.flush()
            except OSError:
                self.closed = True

    def respond(self, request_id: str, result: Mapping[str, object]) -> None:
        """Answer one request."""

        self.send({"type": "response", "id": request_id, "result": result})

    def fail(self, request_id: str | None, body: Mapping[str, object]) -> None:
        """Send the one failure of a request, or of the framing."""

        self.send({"type": "error", "id": request_id, "error": body})

    def emit(self, event: Event) -> None:
        """Send one event, with no money field."""

        self.send(serve_event(event))

    def ask(
        self,
        kind: str,
        params: Mapping[str, object],
        *,
        timeout: float | None = None,
    ) -> Mapping[str, object]:
        """Ask the window one question and wait for its one answer."""

        with self._lock:
            if self.closed:
                raise ReviewCancelled({})
            ask_id = f"a{self._next_ask}"
            self._next_ask += 1
            waiting: queue.Queue[object] = queue.Queue(maxsize=1)
            self._waiting[ask_id] = waiting
        self.send({"type": "ask", "id": ask_id, "ask": kind, "params": params})
        if self.closed:
            with self._lock:
                self._waiting.pop(ask_id, None)
            raise ReviewCancelled({})
        try:
            answer = waiting.get(timeout=timeout)
        except queue.Empty:
            raise ReviewCancelled({}) from None
        finally:
            with self._lock:
                self._waiting.pop(ask_id, None)
        if answer is _CLOSED:
            raise ReviewCancelled({})
        assert isinstance(answer, dict)
        return answer

    def deliver(self, answer: Answer) -> bool:
        """Give one answer to its waiting ask; false for an unknown id."""

        with self._lock:
            waiting = self._waiting.pop(answer.id, None)
        if waiting is None:
            return False
        waiting.put(dict(answer.result))
        return True

    def close(self) -> None:
        """Close the channel and wake every waiting ask."""

        with self._lock:
            self.closed = True
            waiting = list(self._waiting.values())
            self._waiting.clear()
        for one in waiting:
            with contextlib.suppress(queue.Full):
                one.put_nowait(_CLOSED)
