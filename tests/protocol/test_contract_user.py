"""The user-choice requests, run against the fake engine and the real one (S12A-M4-T2)."""

import uuid
from pathlib import Path

from clause_tracer.cli.serve.wire import PROTOCOL_VERSION
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT
from tests.protocol.launchers import Launcher, Running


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


def _send(
    running: Running, request_id: str, method: str, params: object = None
) -> dict[str, object]:
    running.send(_request(request_id, method, params))
    response, _ = running.read_until_response(request_id)
    return response


def _file(tmp_path: Path) -> Path:
    path = tmp_path / "contract.txt"
    path.write_bytes(SAMPLE_CONTRACT.read_bytes())
    return path


def _events_until(running: Running, name: str) -> None:
    while True:
        line = running.read(timeout=60)
        if line.get("type") == "event" and line.get("event") == name:
            return


def _ready_review(running: Running, tmp_path: Path) -> str:
    _hello(running)
    review_id = uuid.uuid4().hex
    response = _send(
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
    response = _send(running, "r2", "update_draft", {"review_id": review_id, "confirm": True})
    assert "result" in response
    response = _send(running, "r3", "start_review", {"review_id": review_id})
    assert response["result"] == {"started": True}
    _events_until(running, "review_ready")
    return review_id


def _positions(running: Running, review_id: str) -> list[str]:
    response = _send(running, "r4", "get_review", {"review_id": review_id})
    review = response["result"]["review"]  # type: ignore[index]
    snapshot = review["playbook_snapshot"]
    return [entry["id"] for entry in snapshot["positions"]]


def _label(
    running: Running, request_id: str, review_id: str, position_id: str
) -> dict[str, object]:
    return _send(
        running,
        request_id,
        "set_label",
        {"review_id": review_id, "position_id": position_id, "decision": "looks_right"},
    )


def test_set_label_counts_checked(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _ready_review(running, tmp_path)
        positions = _positions(running, review_id)
        response = _label(running, "r5", review_id, positions[0])
        result = response["result"]
        assert isinstance(result, dict)
        assert result["checked"] == 1
        assert result["total"] == len(positions)
    finally:
        running.stop()


def test_last_check_and_the_tick_end_done(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _ready_review(running, tmp_path)
        positions = _positions(running, review_id)
        _send(running, "r5", "mark_read", {"review_id": review_id, "read": True})
        result: dict[str, object] = {}
        for index, position_id in enumerate(positions):
            response = _label(running, f"r{index + 6}", review_id, position_id)
            assert isinstance(response["result"], dict)
            result = response["result"]
        assert result["status"] == "done"
    finally:
        running.stop()


def test_undo_goes_back_to_ready(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _ready_review(running, tmp_path)
        positions = _positions(running, review_id)
        _send(running, "r5", "mark_read", {"review_id": review_id, "read": True})
        for index, position_id in enumerate(positions):
            _label(running, f"r{index + 6}", review_id, position_id)
        response = _send(
            running, "r99", "undo_label", {"review_id": review_id, "position_id": positions[0]}
        )
        result = response["result"]
        assert isinstance(result, dict)
        assert result["status"] == "ready_to_check"
    finally:
        running.stop()


def test_a_review_gets_a_new_name(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _ready_review(running, tmp_path)
        named = _send(
            running, "r5", "rename_review", {"review_id": review_id, "name": " Atlas  1 "}
        )
        blank = _send(running, "r6", "rename_review", {"review_id": review_id, "name": "  "})
        assert named["result"] == {"name": "Atlas 1"}
        assert blank["error"]["code"] == -32602  # type: ignore[index]
    finally:
        running.stop()


def test_keep_it_answers_the_days_of_the_setting(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _ready_review(running, tmp_path)
        kept = _send(running, "r5", "keep_review", {"review_id": review_id})
        gone = _send(running, "r6", "keep_review", {"review_id": "0" * 32})
        assert kept["result"] == {"days": 30}
        assert gone["error"]["code"] == "review_not_found"  # type: ignore[index]
    finally:
        running.stop()


def test_start_over_makes_a_second_review(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        old = _ready_review(running, tmp_path)
        new = "e" * 32
        made = _send(running, "r5", "start_over", {"review_id": old, "new_review_id": new})
        kept = _send(running, "r6", "get_review_view", {"review_id": old})
        same = _send(running, "r7", "start_over", {"review_id": old, "new_review_id": old})
        assert made["result"]["status"] == "draft"  # type: ignore[index]
        assert made["result"]["review_id"] == new  # type: ignore[index]
        assert "result" in kept
        assert same["error"] == {"code": -32602, "context": {"field": "new_review_id"}}
    finally:
        running.stop()


def test_a_warning_is_marked_as_read(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _ready_review(running, tmp_path)
        params = {"review_id": review_id, "warning": "unedited_starter"}
        assert _send(running, "r5", "mark_warning_read", params)["result"] == {}
    finally:
        running.stop()


def test_the_practice_review_opens_without_a_key(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        assert _send(running, "r1", "open_practice_review", {})["result"] == {"review_id": "0" * 32}
    finally:
        running.stop()
