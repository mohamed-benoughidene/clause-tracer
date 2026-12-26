"""A slow AI call over the protocol: what answers while it waits (S12D-M2-T6).

The session runs in a thread over pipes, as `serve --stdio` does. The fake AI blocks the
first call of each `rewrite` until the test releases it. Requests are handled one at a time
on the request thread; `cancel` is answered on the reader thread, so it does not wait.
"""

import dataclasses
import json
import os
import queue
import threading
import time
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any, BinaryIO

import pytest

from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.methods import METHODS
from clause_tracer.cli.serve.session import Session
from clause_tracer.cli.serve.tests.test_handlers_write import REPLY
from clause_tracer.cli.serve.wire import PROTOCOL_VERSION, encode_line
from clause_tracer.cli.tests.sample_review_for_tests import run_sample
from clause_tracer.core import AiReply, AiRequest

CLAUSE = "5.5"
QUIET_SECONDS = 1.5
ANSWER_LIMIT_SECONDS = 2.0


class _Blocking:
    """Waits for each `rewrite` call until the test releases it, or its cancel flag is set.

    The wait ends the way the live client's retries do: a cancel sets the flag, and the
    handler then refuses the reply with `review_cancelled`.
    """

    def __init__(self, inner: ScriptedAi) -> None:
        self._inner = inner
        self._count = 0
        self._lock = threading.Lock()
        self.session: Session | None = None
        self.called = [threading.Event() for _ in range(3)]
        self.released = [threading.Event() for _ in range(3)]

    def complete(self, request: AiRequest) -> AiReply:
        if request.step != "rewrite":
            return self._inner.complete(request)
        with self._lock:
            index = self._count
            self._count += 1
        self.called[index].set()
        deadline = time.monotonic() + 20
        while not self.released[index].is_set() and not self._cancelled():
            if time.monotonic() > deadline:
                raise AssertionError("the test never released the call")
            time.sleep(0.01)
        return self._inner.complete(request)

    def _cancelled(self) -> bool:
        flag = self.session.request_flag if self.session is not None else None
        return flag is not None and flag()


class _Lines:
    """Reads the protocol lines of the output pipe on a thread, so a wait can time out."""

    def __init__(self, stream: BinaryIO) -> None:
        self._lines: queue.Queue[bytes] = queue.Queue()
        threading.Thread(target=self._pump, args=(stream,), daemon=True).start()

    def _pump(self, stream: BinaryIO) -> None:
        while True:
            line = stream.readline()
            self._lines.put(line)
            if not line:
                return

    def next(self, timeout: float) -> dict[str, Any] | None:
        try:
            line = self._lines.get(timeout=timeout)
        except queue.Empty:
            return None
        if not line:
            raise AssertionError("the engine closed its output")
        message: dict[str, Any] = json.loads(line)
        return message

    def response_to(self, request_id: str, timeout: float) -> dict[str, Any] | None:
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            message = self.next(remaining)
            if message is None:
                return None
            if message.get("id") == request_id and message.get("type") in ("response", "error"):
                return message


class _Session:
    def __init__(self, tmp_path: Path, blocking: _Blocking) -> None:
        env, review_id = run_sample(tmp_path)
        self.review_id = str(review_id)
        env = dataclasses.replace(env, ai_client=blocking)
        in_r, in_w = os.pipe()
        out_r, out_w = os.pipe()
        self._in_w = in_w
        self._writer = os.fdopen(out_w, "wb")
        self.lines = _Lines(os.fdopen(out_r, "rb", buffering=0))
        session = Session(env=env, channel=Channel(self._writer), methods=METHODS)
        blocking.session = session
        self._thread = threading.Thread(
            target=lambda: session.run(os.fdopen(in_r, "rb")), daemon=True
        )
        self._thread.start()

    def send(self, request_id: str, method: str, params: Mapping[str, object]) -> None:
        line = encode_line(
            {
                "protocol_version": PROTOCOL_VERSION,
                "type": "request",
                "id": request_id,
                "method": method,
                "params": dict(params),
            }
        )
        os.write(self._in_w, line)

    def close(self) -> None:
        os.close(self._in_w)
        self._thread.join(timeout=20)
        self._writer.close()


@pytest.fixture
def session(tmp_path: Path) -> Iterator[tuple[_Session, _Blocking]]:
    blocking = _Blocking(ScriptedAi({"rewrite": [REPLY, REPLY, REPLY]}))
    running = _Session(tmp_path, blocking)
    running.send("h0", "hello", {"app_version": "test"})
    hello = running.lines.response_to("h0", timeout=15)
    assert hello is not None and hello["type"] == "response"
    yield running, blocking
    blocking.released[0].set()
    blocking.released[1].set()
    blocking.released[2].set()
    running.close()


def test_a_waiting_rewrite_lets_cancel_answer_and_get_review_waits(
    session: tuple[_Session, _Blocking],
) -> None:
    """get_review waits behind the rewrite (one request at a time); cancel answers at once."""

    running, blocking = session
    review = {"review_id": running.review_id}
    running.send("r1", "rewrite_clause", {**review, "clause_id": CLAUSE, "instruction": "Shorter."})
    assert blocking.called[0].wait(15)

    running.send("r2", "get_review", review)
    assert running.lines.response_to("r2", timeout=QUIET_SECONDS) is None

    started = time.monotonic()
    running.send("r3", "cancel", review)
    answer = running.lines.response_to("r3", timeout=ANSWER_LIMIT_SECONDS)
    assert answer is not None and answer["result"] == {"cancelling": True}
    assert time.monotonic() - started < ANSWER_LIMIT_SECONDS

    blocking.released[0].set()
    first = running.lines.response_to("r1", timeout=15)
    # A reply that comes back after the cancel is kept. The flag stops the next AI call.
    assert first is not None and first["type"] == "response"
    assert first["result"]["result"] == "rewritten"
    assert running.lines.response_to("r2", timeout=15) is not None


def test_the_end_of_one_rewrite_does_not_touch_the_next_cancel_flag(
    session: tuple[_Session, _Blocking],
) -> None:
    """A second rewrite starts clean. Its own cancel works. A cancel after it ends does nothing."""

    running, blocking = session
    review = {"review_id": running.review_id}
    params = {**review, "clause_id": CLAUSE, "instruction": "Shorter."}

    running.send("r1", "rewrite_clause", params)
    assert blocking.called[0].wait(15)
    running.send("r2", "cancel", review)
    assert running.lines.response_to("r2", timeout=ANSWER_LIMIT_SECONDS) is not None
    blocking.released[0].set()
    assert running.lines.response_to("r1", timeout=15) is not None

    # A different instruction, so the store does not answer it from the first call's record.
    running.send("r3", "rewrite_clause", {**params, "instruction": "Plainer."})
    if not blocking.called[1].wait(15):
        seen = []
        while (line := running.lines.next(1.0)) is not None:
            seen.append(line)
        raise AssertionError(f"second rewrite never called: {seen[-6:]}")
    assert running.lines.response_to("r3", timeout=QUIET_SECONDS) is None

    running.send("r4", "cancel", review)
    answer = running.lines.response_to("r4", timeout=ANSWER_LIMIT_SECONDS)
    assert answer is not None and answer["result"] == {"cancelling": True}
    blocking.released[1].set()
    # The cancel belonged to this call, and the reply that came back is kept, as with the first.
    second = running.lines.response_to("r3", timeout=15)
    assert second is not None and second["type"] == "response"
    assert second["result"]["result"] == "rewritten"

    running.send("r5", "cancel", review)
    after = running.lines.response_to("r5", timeout=ANSWER_LIMIT_SECONDS)
    assert after is not None and after["result"] == {"cancelling": False}
