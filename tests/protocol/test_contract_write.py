"""The writing requests, run against the fake engine and the real one (S12A-M4-T3)."""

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


def _draft(running: Running, tmp_path: Path) -> str:
    _hello(running)
    review_id = uuid.uuid4().hex
    response = _send(
        running, "r1", "create_draft", {"review_id": review_id, "path": str(_file(tmp_path))}
    )
    assert "result" in response
    return review_id


def test_rewrite_without_replies_is_sending_closed(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        review_id = _draft(running, tmp_path)
        response = _send(
            running,
            "r2",
            "rewrite_clause",
            {"review_id": review_id, "clause_id": "1", "instruction": "Make it shorter."},
        )
        assert response["error"]["code"] == "sending_closed"  # type: ignore[index]
    finally:
        running.stop()


def test_discard_is_safe_to_repeat(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        review_id = _draft(running, tmp_path)
        first = _send(
            running, "r2", "discard_suggestion", {"review_id": review_id, "clause_id": "1"}
        )
        second = _send(
            running, "r3", "discard_suggestion", {"review_id": review_id, "clause_id": "1"}
        )
        assert first["result"] == {}
        assert second["result"] == {}
    finally:
        running.stop()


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


def test_build_report_works_with_no_client(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _ready_review(running, tmp_path)
        response = _send(
            running,
            "r9",
            "build_report",
            {
                "review_id": review_id,
                "output": str(tmp_path / "report.pdf"),
                "force": False,
                "include_notes": False,
                "format": "summary",
            },
        )
        result = response["result"]
        assert isinstance(result, dict)
        assert set(result) == {"path", "notices"}
    finally:
        running.stop()
