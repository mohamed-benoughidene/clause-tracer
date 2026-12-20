"""The view request, run against the fake engine and the real one (S12B-M5-T0)."""

import uuid
from pathlib import Path
from typing import Any, cast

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
    review = cast("dict[str, Any]", response["result"])["review"]
    snapshot = review["playbook_snapshot"]
    return [entry["id"] for entry in snapshot["positions"]]


def _view(running: Running, request_id: str, review_id: str) -> dict[str, Any]:
    response = _send(running, request_id, "get_review_view", {"review_id": review_id})
    return cast("dict[str, Any]", response["result"])["view"]


def test_view_after_review_ready(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _ready_review(running, tmp_path)
        view = _view(running, "r5", review_id)
        positions = _positions(running, review_id)
        assert view["total"] == len(positions)
        assert view["checked"] == 0
        assert sum(len(ids) for ids in view["groups"].values()) == view["total"]
        assert all(entry["check"] is None for entry in view["positions"])
        assert view["law_line"]["written_by"] == "code"
        assert set(view["counts"]) == {"walk_away", "unsure", "acceptable", "preferred"}
        assert set(view["positions"][0]) >= {"position_id", "topic", "level", "panel", "check"}
    finally:
        running.stop()


def test_view_after_set_label_holds_the_check(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _ready_review(running, tmp_path)
        position_id = _positions(running, review_id)[0]
        _send(
            running,
            "r5",
            "set_label",
            {"review_id": review_id, "position_id": position_id, "decision": "looks_right"},
        )
        view = _view(running, "r6", review_id)
        entry = next(one for one in view["positions"] if one["position_id"] == position_id)
        assert entry["check"]["decision"] == "looks_right"
        assert view["checked"] == 1
    finally:
        running.stop()
