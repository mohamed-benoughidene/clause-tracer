"""Tests for `EngineClient`: requests, events, asks and the end of the engine."""

import sys
import threading
import time
from collections.abc import Iterator, Mapping
from pathlib import Path

import pytest

from clause_tracer_shell.client import EngineClient, EngineError
from clause_tracer_shell.tests.engines import fake_engine_command

# An engine that answers `hello`, then answers every request with an id-less error.
_FRAMING_FAULT_ENGINE = """
import json, sys
while True:
    line = sys.stdin.buffer.readline()
    if not line:
        break
    message = json.loads(line)
    if message.get("type") != "request":
        continue
    if message["method"] == "hello":
        result = {"protocol_version": "1.0.0", "app_version": "t", "store": "ready"}
        body = {"type": "response", "id": message["id"], "result": result}
    else:
        error = {"code": -32700, "context": {"reason": "not_json"}}
        body = {"type": "error", "id": None, "error": error}
    sys.stdout.write(json.dumps({"protocol_version": "1.0.0", **body}) + "\\n")
    sys.stdout.flush()
"""


# An engine that answers `hello`, closes its output and stays alive.
_END_WITHOUT_EXIT_ENGINE = """
import json, os, sys, time
line = sys.stdin.buffer.readline()
message = json.loads(line)
result = {"protocol_version": "1.0.0", "app_version": "t", "store": "ready"}
body = {"protocol_version": "1.0.0", "type": "response", "id": message["id"], "result": result}
sys.stdout.write(json.dumps(body) + "\\n")
sys.stdout.flush()
os.close(1)
time.sleep(60)
"""

# An engine that writes two large replies while a large request is being written.
_FLOOD_ENGINE = """
import json, sys

_BIG = "x" * 200_000


def _write(message):
    message["protocol_version"] = "1.0.0"
    sys.stdout.write(json.dumps(message) + "\\n")
    sys.stdout.flush()


while True:
    line = sys.stdin.buffer.readline()
    if not line:
        break
    message = json.loads(line)
    if message.get("type") != "request":
        continue
    request_id = message["id"]
    method = message["method"]
    if method == "hello":
        result = {"protocol_version": "1.0.0", "app_version": "t", "store": "ready"}
        _write({"type": "response", "id": request_id, "result": result})
    elif method == "flood_on_next":
        _write({"type": "event", "event": "started", "data": {}})
        first = sys.stdin.buffer.read(1)
        _write({"type": "response", "id": "unknown", "result": {"data": _BIG}})
        _write({"type": "response", "id": "unknown", "result": {"data": _BIG}})
        rest = sys.stdin.buffer.readline()
        big = json.loads(first + rest)
        length = len(big["params"]["text"])
        _write({"type": "response", "id": big["id"], "result": {"length": length}})
        _write({"type": "response", "id": request_id, "result": {}})
    else:
        error = {"code": -32601, "context": {"method": method}}
        _write({"type": "error", "id": request_id, "error": error})
"""


@pytest.fixture
def client() -> Iterator[EngineClient]:
    one = EngineClient(fake_engine_command())
    one.start("t")
    yield one
    one.close()


def _script_command(folder: Path, source: str) -> list[str]:
    path = folder / "engine.py"
    path.write_bytes(source.encode("utf-8"))
    return [sys.executable, str(path)]


def test_start_sends_hello_first(client: EngineClient) -> None:
    assert client.hello_result == {
        "protocol_version": "1.0.0",
        "app_version": "t",
        "store": "ready",
    }


def test_late_response_is_dropped(client: EngineClient) -> None:
    with pytest.raises(EngineError) as raised:
        client.call("ping_event", {}, timeout=0)

    assert raised.value.code == "timeout"
    assert client.call("list_reviews", {}) == {"reviews": []}


def test_ask_without_a_handler_is_cancelled() -> None:
    client = EngineClient(fake_engine_command())
    client.start("t")
    try:
        assert client.call("ask_me", {}) == {"echo": {"cancelled": True}}
    finally:
        client.close()


def test_framing_fault_wakes_waiters(tmp_path: Path) -> None:
    command = _script_command(tmp_path, _FRAMING_FAULT_ENGINE)
    client = EngineClient(command)
    client.start("t")
    try:
        with pytest.raises(EngineError) as raised:
            client.call("anything", {})
    finally:
        client.close()

    assert raised.value.code == -32700


def test_call_returns_result(client: EngineClient) -> None:
    assert client.call("get_settings", {}) == {"settings": {"theme": "system", "text_size": 100}}


def test_error_raises_engine_error(client: EngineClient) -> None:
    with pytest.raises(EngineError) as raised:
        client.call("no_such_method", {})

    assert raised.value.code == -32601
    assert raised.value.context == {"method": "no_such_method"}


def test_ids_count_in_order(client: EngineClient) -> None:
    client.call("ping_event", {})
    client.call("ping_event", {})
    events, _last = client.events_after(0, 30)

    ids = []
    for event in events:
        data = event["data"]
        assert isinstance(data, dict)
        ids.append(data["id"])
    assert ids == ["c2", "c3"]


def test_events_have_numbers(client: EngineClient) -> None:
    client.call("ping_event", {})
    client.call("ping_event", {})
    events, _last = client.events_after(0, 30)

    assert [event["seq"] for event in events] == [1, 2]


def test_events_after_skips_seen(client: EngineClient) -> None:
    client.call("ping_event", {})
    client.call("ping_event", {})
    events, last = client.events_after(1, 5)

    assert [event["seq"] for event in events] == [2]
    assert last == 2


def test_events_after_waits_and_returns_all(client: EngineClient) -> None:
    client.call("ping_event", {})
    events, last = client.events_after(0, 30)

    assert len(events) == 1
    assert last == 1


def test_events_timeout_returns_the_same_position(client: EngineClient) -> None:
    assert client.events_after(0, 0.2) == ([], 0)


def test_a_second_reader_sees_the_same_events(client: EngineClient) -> None:
    client.call("ping_event", {})
    first, _last = client.events_after(0, 30)
    second, _last = client.events_after(0, 30)

    assert first == second
    assert len(first) == 1


def test_old_position_gets_the_buffer(client: EngineClient) -> None:
    client.call("ping_events", {"count": 2_100})
    events, last = client.events_after(0, 30)

    assert len(events) == 2_000
    assert events[0]["seq"] == 101
    assert events[-1]["seq"] == 2_100
    assert last == 2_100


def test_position_is_zero_at_start(client: EngineClient) -> None:
    assert client.position() == 0


def test_post_local_gets_a_seq(client: EngineClient) -> None:
    assert client.post_local({"event": "ask_passphrase", "ask_id": "a1"}) == 1
    assert client.post_local({"event": "ask_yes_no", "ask_id": "a2"}) == 2

    events, last = client.events_after(0, 5)

    assert events == [
        {"event": "ask_passphrase", "ask_id": "a1", "seq": 1},
        {"event": "ask_yes_no", "ask_id": "a2", "seq": 2},
    ]
    assert last == 2


def test_ask_is_answered() -> None:
    client = EngineClient(fake_engine_command(), on_ask=lambda _kind, _body: {"passphrase": "x"})
    client.start("t")
    try:
        assert client.call("ask_me", {}) == {"echo": {"passphrase": "x"}}
    finally:
        client.close()


def _raise_handler(_kind: str, _body: Mapping[str, object]) -> Mapping[str, object]:
    raise RuntimeError("the handler failed")


def test_ask_handler_exception_answers_cancelled() -> None:
    client = EngineClient(fake_engine_command(), on_ask=_raise_handler)
    client.start("t")
    try:
        assert client.call("ask_me", {}, timeout=5) == {"echo": {"cancelled": True}}
    finally:
        client.close()


def test_engine_death_wakes_a_call(client: EngineClient) -> None:
    with pytest.raises(EngineError) as raised:
        client.call("die", {})

    assert raised.value.code == "engine_gone"


def test_call_after_the_reader_saw_the_end_raises_engine_gone(tmp_path: Path) -> None:
    command = _script_command(tmp_path, _END_WITHOUT_EXIT_ENGINE)
    # On Windows the venv's python.exe is a launcher that holds its own copy of
    # the output pipe, so closing stdout in the script would not end the pipe.
    command[0] = getattr(sys, "_base_executable", sys.executable)
    client = EngineClient(command)
    client.start("t")
    try:
        events, _last = client.events_after(0, 30)
        assert [event["event"] for event in events] == ["engine_gone"]
        with pytest.raises(EngineError) as raised:
            client.call("get_settings", {}, timeout=30)
        assert raised.value.code == "engine_gone"
    finally:
        client.close(grace=0.5)


def test_close_ends_the_process() -> None:
    client = EngineClient(fake_engine_command())
    client.start("t")

    code = client.close()

    assert code == 0
    assert client.alive is False


def test_two_calls_from_two_threads(client: EngineClient) -> None:
    expected = {
        "list_reviews": {"reviews": []},
        "get_settings": {"settings": {"theme": "system", "text_size": 100}},
    }
    problems: list[object] = []

    def work(method: str) -> None:
        for _ in range(5):
            try:
                result = client.call(method, {})
            except Exception as error:
                problems.append(error)
                return
            if result != expected[method]:
                problems.append((method, result))

    threads = [threading.Thread(target=work, args=(method,)) for method in expected]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert problems == []


def test_large_request_during_a_large_reply_does_not_stall(tmp_path: Path) -> None:
    command = _script_command(tmp_path, _FLOOD_ENGINE)
    client = EngineClient(command)
    client.start("t")
    flood = threading.Thread(target=client.call, args=("flood_on_next", {}), daemon=True)
    big = threading.Thread(
        target=client.call,
        args=("echo_big", {"text": "x" * 200_000}),
        daemon=True,
    )
    try:
        flood.start()
        events, _last = client.events_after(0, 30)
        assert [event["event"] for event in events] == ["started"]
        started = time.monotonic()
        big.start()
        big.join(10)
        flood.join(10)
        assert not big.is_alive()
        assert not flood.is_alive()
        assert time.monotonic() - started < 10
    finally:
        if big.is_alive() or flood.is_alive():
            process = client._process
            if process is not None:
                process.kill()
        client.close(grace=0.5)


def test_a_request_sent_after_start_begin_waits_behind_hello() -> None:
    client = EngineClient(fake_engine_command())
    client.start_begin("t")
    try:
        assert client.call("list_reviews", {}) == {"reviews": []}
        assert client.start_finish()["store"] == "ready"
        assert client.hello_result["store"] == "ready"
    finally:
        client.close()
