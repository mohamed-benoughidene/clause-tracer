"""The run requests, run against the fake engine and the real one (S12A-M3-T8)."""

import time
import uuid
from pathlib import Path

import pytest

from clause_tracer.cli.serve.events_out import has_money_key
from clause_tracer.cli.serve.wire import PROTOCOL_VERSION
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT
from tests.protocol.launchers import Launcher, RunGate, Running


def _request(request_id: str, method: str, params: object = None) -> dict[str, object]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "type": "request",
        "id": request_id,
        "method": method,
        "params": {} if params is None else params,
    }


def _hello(running: Running) -> None:
    running.send(_request("r0", "hello", {"app_version": "test"}))
    running.read_until_response("r0")


def _file(tmp_path: Path) -> Path:
    path = tmp_path / "contract.txt"
    path.write_bytes(SAMPLE_CONTRACT.read_bytes())
    return path


def _send(
    running: Running, request_id: str, method: str, params: object = None
) -> tuple[dict[str, object], list[dict[str, object]]]:
    running.send(_request(request_id, method, params))
    return running.read_until_response(request_id)


def _ready_draft(running: Running, tmp_path: Path) -> str:
    review_id = uuid.uuid4().hex
    response, _ = _send(
        running,
        "r1",
        "create_draft",
        {
            "review_id": review_id,
            "path": str(_file(tmp_path)),
            "parties": [{"name": "Zebulon Quillfeather", "address": None, "yours": True}],
        },
    )
    assert "result" in response
    response, _ = _send(running, "r2", "update_draft", {"review_id": review_id, "confirm": True})
    assert "result" in response
    return review_id


def _events_until(
    running: Running, name: str, seen: list[dict[str, object]]
) -> list[dict[str, object]]:
    events = [one for one in seen if one.get("type") == "event"]
    while not any(event.get("event") == name for event in events):
        line = running.read(timeout=30)
        if line.get("type") == "event":
            events.append(line)
    return events


def _send_after_the_run(
    running: Running, request_id: str, method: str, params: object
) -> tuple[dict[str, object], list[dict[str, object]]]:
    """Send a request, and retry while the run thread still clears its state."""

    for _ in range(100):
        response, others = _send(running, request_id, method, params)
        error = response.get("error")
        if not isinstance(error, dict) or error.get("code") != "review_running":
            return response, others
        time.sleep(0.02)
    raise AssertionError("the run did not clear its state")


def _start_to_ready(
    running: Running, review_id: str
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    response, others = _send(running, "r3", "start_review", {"review_id": review_id})
    assert response["result"] == {"started": True}
    return _events_until(running, "review_ready", []), others


def test_start_review_without_replies_is_sending_closed(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        review_id = uuid.uuid4().hex
        running.send(
            _request(
                "r1",
                "create_draft",
                {
                    "review_id": review_id,
                    "path": str(_file(tmp_path)),
                    "parties": [{"name": "Zebulon Quillfeather", "address": None, "yours": True}],
                },
            )
        )
        running.read_until_response("r1")
        running.send(_request("r2", "update_draft", {"review_id": review_id, "confirm": True}))
        running.read_until_response("r2")
        running.send(_request("r3", "start_review", {"review_id": review_id}))
        response, _ = running.read_until_response("r3")

        assert response["error"]["code"] == "sending_closed"  # type: ignore[index]
    finally:
        running.stop()


def test_a_review_runs_to_ready_and_the_events_arrive_in_order(
    launcher: Launcher, tmp_path: Path
) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        _hello(running)
        review_id = _ready_draft(running, tmp_path)
        events, _ = _start_to_ready(running, review_id)
        names = [event["event"] for event in events]
        assert names[-1] == "review_ready"
        assert names.count("review_ready") == 1
        started = [event["index"] for event in events if event["event"] == "step_started"]
        assert started == list(range(1, len(started) + 1))
        assert all(event["review_id"] == review_id for event in events)
    finally:
        running.stop()


@pytest.mark.launchers("fake", "real")
def test_second_start_is_review_running(launcher: Launcher, tmp_path: Path) -> None:
    gate = RunGate()
    running = launcher.start(tmp_path, saved_replies=True, gate=gate)
    try:
        _hello(running)
        review_id = _ready_draft(running, tmp_path)
        response, _ = _send(running, "r3", "start_review", {"review_id": review_id})
        assert response["result"] == {"started": True}
        assert gate.reached.wait(30)
        response, _ = _send(running, "r4", "start_review", {"review_id": review_id})
        assert response["error"]["code"] == "review_running"  # type: ignore[index]
        gate.open()
        _events_until(running, "review_ready", [])
    finally:
        running.stop()


@pytest.mark.launchers("fake", "real")
def test_cancel_stops_a_run(launcher: Launcher, tmp_path: Path) -> None:
    gate = RunGate()
    running = launcher.start(tmp_path, saved_replies=True, gate=gate)
    try:
        _hello(running)
        review_id = _ready_draft(running, tmp_path)
        _send(running, "r3", "start_review", {"review_id": review_id})
        assert gate.reached.wait(30)
        response, _ = _send(running, "r4", "cancel", {"review_id": review_id})
        assert response["result"] == {"cancelling": True}
        gate.open()
        events = _events_until(running, "review_interrupted", [])
        assert events[-1]["event"] == "review_interrupted"
    finally:
        running.stop()


@pytest.mark.launchers("fake", "real")
def test_resume_after_cancel_finishes(launcher: Launcher, tmp_path: Path) -> None:
    gate = RunGate()
    running = launcher.start(tmp_path, saved_replies=True, gate=gate)
    try:
        _hello(running)
        review_id = _ready_draft(running, tmp_path)
        _send(running, "r3", "start_review", {"review_id": review_id})
        assert gate.reached.wait(30)
        _send(running, "r4", "cancel", {"review_id": review_id})
        gate.open()
        _events_until(running, "review_interrupted", [])
        response, others = _send_after_the_run(
            running, "r5", "resume_review", {"review_id": review_id}
        )
        assert response["result"] == {"started": True}
        events = _events_until(running, "review_ready", others)
        assert events[-1]["event"] == "review_ready"
    finally:
        running.stop()


def test_no_event_holds_a_money_key(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        _hello(running)
        review_id = _ready_draft(running, tmp_path)
        events, _ = _start_to_ready(running, review_id)
        assert events
        assert not any(has_money_key(event) for event in events)
    finally:
        running.stop()
