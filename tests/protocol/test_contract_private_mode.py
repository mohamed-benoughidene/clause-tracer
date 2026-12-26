"""The set_private_mode request, run against the fake engine, the real one and a child process.

S12D-M1-T2: a Draft or an interrupted review takes the mode; nothing is sent, and no question is
asked, because the window asks before "off".
"""

import time
import uuid
from pathlib import Path

from clause_tracer.cli.serve.wire import PROTOCOL_VERSION
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT
from tests.protocol.launchers import Launcher, Running

FRAMING_BAD_PARAMS = -32602


def _request(request_id: str, method: str, params: object = None) -> dict[str, object]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "type": "request",
        "id": request_id,
        "method": method,
        "params": {} if params is None else params,
    }


def _send(
    running: Running, request_id: str, method: str, params: object = None
) -> tuple[dict[str, object], list[dict[str, object]]]:
    running.send(_request(request_id, method, params))
    return running.read_until_response(request_id)


def _hello(running: Running) -> None:
    running.send(_request("r0", "hello", {"app_version": "test"}))
    running.read_until_response("r0")


def _draft(running: Running, tmp_path: Path) -> str:
    path = tmp_path / "contract.txt"
    path.write_bytes(SAMPLE_CONTRACT.read_bytes())
    review_id = uuid.uuid4().hex
    response, _ = _send(
        running,
        "r1",
        "create_draft",
        {
            "review_id": review_id,
            "path": str(path),
            "parties": [{"name": "Zebulon Quillfeather", "address": None, "yours": True}],
        },
    )
    assert "result" in response
    return review_id


def _ready_review(running: Running, tmp_path: Path) -> str:
    review_id = _draft(running, tmp_path)
    response, _ = _send(running, "r2", "update_draft", {"review_id": review_id, "confirm": True})
    assert "result" in response
    response, _ = _send(running, "r3", "start_review", {"review_id": review_id})
    assert response["result"] == {"started": True}
    while True:
        line = running.read(timeout=30)
        if line.get("type") == "event" and line.get("event") == "review_ready":
            break
    for _ in range(100):
        response, _ = _send(
            running, "r4", "set_private_mode", {"review_id": review_id, "private_mode": "off"}
        )
        error = response.get("error")
        if not isinstance(error, dict) or error.get("code") != "review_running":
            return review_id
        time.sleep(0.02)
    raise AssertionError("the run did not clear its state")


def test_a_draft_takes_the_mode_with_no_question(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        review_id = _draft(running, tmp_path)

        response, others = _send(
            running, "r2", "set_private_mode", {"review_id": review_id, "private_mode": "off"}
        )

        assert response["result"] == {"private_mode": "off"}
        assert not [line for line in others if line.get("type") == "ask"]
    finally:
        running.stop()


def test_a_bad_mode_is_refused_as_bad_params(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        review_id = _draft(running, tmp_path)

        response, _ = _send(
            running, "r2", "set_private_mode", {"review_id": review_id, "private_mode": "maybe"}
        )

        assert response["error"] == {  # type: ignore[comparison-overlap]
            "code": FRAMING_BAD_PARAMS,
            "context": {"field": "private_mode"},
        }
    finally:
        running.stop()


def test_an_unknown_review_is_not_found(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        review_id = uuid.uuid4().hex

        response, _ = _send(
            running, "r2", "set_private_mode", {"review_id": review_id, "private_mode": "off"}
        )

        assert response["error"]["code"] == "review_not_found"  # type: ignore[index]
    finally:
        running.stop()


def test_a_ready_review_is_refused_and_nothing_changes(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        _hello(running)
        review_id = _ready_review(running, tmp_path)

        response, _ = _send(
            running, "r5", "set_private_mode", {"review_id": review_id, "private_mode": "off"}
        )

        assert response["error"]["code"] == "not_interrupted"  # type: ignore[index]
    finally:
        running.stop()
