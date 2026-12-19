"""The channel: lines out, and the engine's questions to the window (S12A-M2-T5)."""

import io
import json
import threading
import time
from decimal import Decimal
from typing import BinaryIO, cast

import pytest

from clause_tracer.cli.events import CallFinished
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.events_out import has_money_key
from clause_tracer.cli.serve.wire import Answer, parse_line
from clause_tracer.core import ReviewCancelled, ReviewId


class _BrokenWriter:
    def write(self, data: bytes) -> int:
        raise BrokenPipeError

    def flush(self) -> None:
        raise BrokenPipeError


def _next_line(writer: io.BytesIO, offset: int) -> tuple[dict[str, object], int]:
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        data = writer.getvalue()
        end = data.find(b"\n", offset)
        if end != -1:
            return json.loads(data[offset:end]), end + 1
        time.sleep(0.001)
    raise AssertionError("no line was written")


def _ask_in_a_thread(
    channel: Channel, writer: io.BytesIO, kind: str, offset: int
) -> tuple[threading.Thread, dict[str, object], int, dict[str, object]]:
    outcome: dict[str, object] = {}

    def work() -> None:
        try:
            outcome["result"] = channel.ask(kind, {})
        except BaseException as error:  # noqa: BLE001 - the test reads it back
            outcome["error"] = error

    thread = threading.Thread(target=work)
    thread.start()
    line, new_offset = _next_line(writer, offset)
    return thread, line, new_offset, outcome


def test_respond_writes_one_line() -> None:
    writer = io.BytesIO()
    Channel(writer).respond("r1", {"a": 1})
    lines = writer.getvalue().splitlines()
    assert len(lines) == 1
    line = json.loads(lines[0])
    assert line["type"] == "response"
    assert line["id"] == "r1"
    assert line["result"] == {"a": 1}
    assert line["protocol_version"] == "1.0.0"


def test_fail_writes_an_error_line() -> None:
    writer = io.BytesIO()
    Channel(writer).fail("r1", {"code": "x", "context": {}})
    line = json.loads(writer.getvalue())
    assert line["type"] == "error"
    assert line["id"] == "r1"
    assert line["error"] == {"code": "x", "context": {}}


def test_emit_writes_an_event_with_no_money_key() -> None:
    writer = io.BytesIO()
    channel = Channel(writer)
    channel.emit(
        CallFinished(
            review_id=ReviewId("r1"),
            step="judge",
            attempt=1,
            cost_usd=Decimal("0.01"),
            input_tokens=1,
            cached_input_tokens=0,
            output_tokens=1,
        )
    )
    assert not has_money_key(json.loads(writer.getvalue()))


def test_two_threads_write_whole_lines() -> None:
    writer = io.BytesIO()
    channel = Channel(writer)

    def work(start: int) -> None:
        for number in range(200):
            channel.send({"type": "answer", "id": f"{start}-{number}", "result": {}})

    threads = [threading.Thread(target=work, args=(start,)) for start in (0, 1)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    lines = writer.getvalue().splitlines()
    assert len(lines) == 400
    for line in lines:
        assert isinstance(parse_line(line), Answer)


def test_ask_waits_for_its_answer() -> None:
    writer = io.BytesIO()
    channel = Channel(writer)
    thread, line, _, outcome = _ask_in_a_thread(channel, writer, "passphrase", 0)
    assert line["type"] == "ask"
    assert line["ask"] == "passphrase"
    assert channel.deliver(Answer(id=str(line["id"]), result={"passphrase": "x"}))
    thread.join(timeout=2)
    assert outcome["result"] == {"passphrase": "x"}


def test_ask_ids_count_from_one() -> None:
    writer = io.BytesIO()
    channel = Channel(writer)
    ids = []
    offset = 0
    for _ in range(2):
        thread, line, offset, _ = _ask_in_a_thread(channel, writer, "passphrase", offset)
        ids.append(line["id"])
        channel.deliver(Answer(id=str(line["id"]), result={"passphrase": "x"}))
        thread.join(timeout=2)
    assert ids == ["a1", "a2"]


def test_unknown_answer_returns_false() -> None:
    channel = Channel(io.BytesIO())
    assert not channel.deliver(Answer(id="a9", result={}))


def test_close_wakes_a_waiting_ask() -> None:
    writer = io.BytesIO()
    channel = Channel(writer)
    thread, _, _, outcome = _ask_in_a_thread(channel, writer, "passphrase", 0)
    channel.close()
    thread.join(timeout=2)
    assert isinstance(outcome["error"], ReviewCancelled)


def test_ask_timeout_raises() -> None:
    channel = Channel(io.BytesIO())
    with pytest.raises(ReviewCancelled):
        channel.ask("passphrase", {}, timeout=0.05)


def test_send_after_a_broken_pipe_sets_closed_and_does_not_raise() -> None:
    channel = Channel(cast(BinaryIO, _BrokenWriter()))
    channel.send({"type": "answer", "id": "r1", "result": {}})
    assert channel.closed


def test_ask_on_a_broken_pipe_raises_at_once() -> None:
    channel = Channel(cast(BinaryIO, _BrokenWriter()))
    with pytest.raises(ReviewCancelled):
        channel.ask("passphrase", {})


def test_ask_result_is_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    writer = io.BytesIO()
    channel = Channel(writer)
    with caplog.at_level(0):
        thread, line, _, _ = _ask_in_a_thread(channel, writer, "passphrase", 0)
        channel.deliver(Answer(id=str(line["id"]), result={"passphrase": "hunter2"}))
        thread.join(timeout=2)
    assert all("hunter2" not in record.getMessage() for record in caplog.records)
