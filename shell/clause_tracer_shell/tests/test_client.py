"""Tests for `EngineClient`: requests, events, asks and the end of the engine."""

import sys
import threading
from collections.abc import Iterator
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
    events, _last = client.events_after(0, 5)

    ids = []
    for event in events:
        data = event["data"]
        assert isinstance(data, dict)
        ids.append(data["id"])
    assert ids == ["c2", "c3"]


def test_events_have_numbers(client: EngineClient) -> None:
    client.call("ping_event", {})
    client.call("ping_event", {})
    events, _last = client.events_after(0, 5)

    assert [event["seq"] for event in events] == [1, 2]


def test_events_after_skips_seen(client: EngineClient) -> None:
    client.call("ping_event", {})
    client.call("ping_event", {})
    events, last = client.events_after(1, 5)

    assert [event["seq"] for event in events] == [2]
    assert last == 2


def test_events_after_waits_and_returns_all(client: EngineClient) -> None:
    client.call("ping_event", {})
    events, last = client.events_after(0, 5)

    assert len(events) == 1
    assert last == 1


def test_events_timeout_returns_the_same_position(client: EngineClient) -> None:
    assert client.events_after(0, 0.2) == ([], 0)


def test_a_second_reader_sees_the_same_events(client: EngineClient) -> None:
    client.call("ping_event", {})
    first, _last = client.events_after(0, 5)
    second, _last = client.events_after(0, 5)

    assert first == second
    assert len(first) == 1


def test_old_position_gets_the_buffer(client: EngineClient) -> None:
    client.call("ping_events", {"count": 2_100})
    events, last = client.events_after(0, 5)

    assert len(events) == 2_000
    assert events[0]["seq"] == 101
    assert events[-1]["seq"] == 2_100
    assert last == 2_100


def test_position_is_zero_at_start(client: EngineClient) -> None:
    assert client.position() == 0


def test_ask_is_answered() -> None:
    client = EngineClient(fake_engine_command(), on_ask=lambda _kind, _body: {"passphrase": "x"})
    client.start("t")
    try:
        assert client.call("ask_me", {}) == {"echo": {"passphrase": "x"}}
    finally:
        client.close()


def test_engine_death_wakes_a_call(client: EngineClient) -> None:
    with pytest.raises(EngineError) as raised:
        client.call("die", {})

    assert raised.value.code == "engine_gone"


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
