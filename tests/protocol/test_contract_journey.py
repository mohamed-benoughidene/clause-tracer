"""The whole journey, run on the real engine and the process launcher (S12A-M6-T1)."""

import uuid
from pathlib import Path

import pytest

from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT
from tests.protocol.launchers import Launcher, Running


def _request(request_id: str, method: str, params: object = None) -> dict[str, object]:
    from clause_tracer.cli.serve.wire import PROTOCOL_VERSION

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
) -> tuple[dict[str, object], list[dict[str, object]]]:
    running.send(_request(request_id, method, params))
    return running.read_until_response(request_id)


def _file(tmp_path: Path) -> Path:
    path = tmp_path / "contract.txt"
    path.write_bytes(SAMPLE_CONTRACT.read_bytes())
    return path


def _events_until(
    running: Running, name: str, seen: list[dict[str, object]]
) -> list[dict[str, object]]:
    events = [one for one in seen if one.get("type") == "event"]
    while not any(event.get("event") == name for event in events):
        line = running.read(timeout=60)
        if line.get("type") == "event":
            events.append(line)
    return events


def _draft_and_confirm(running: Running, tmp_path: Path) -> str:
    _hello(running)
    review_id = uuid.uuid4().hex
    response, _ = _send(
        running,
        "r1",
        "create_draft",
        {"review_id": review_id, "path": str(_file(tmp_path))},
    )
    assert "result" in response
    response, _ = _send(
        running,
        "r2",
        "update_draft",
        {
            "review_id": review_id,
            "parties": [{"name": "Zebulon Quillfeather", "address": None, "yours": True}],
            "confirm": True,
        },
    )
    assert "result" in response
    return review_id


def _positions(running: Running, review_id: str) -> list[str]:
    response, _ = _send(running, "r4", "get_review", {"review_id": review_id})
    review = response["result"]["review"]  # type: ignore[index]
    snapshot = review["playbook_snapshot"]
    return [entry["id"] for entry in snapshot["positions"]]


@pytest.mark.real_only
@pytest.mark.launchers("real", "process")
def test_the_whole_journey(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _draft_and_confirm(running, tmp_path)
        response, others = _send(running, "r3", "start_review", {"review_id": review_id})
        assert response["result"] == {"started": True}
        events = _events_until(running, "review_ready", others)
        assert events[-1]["event"] == "review_ready"

        positions = _positions(running, review_id)
        assert positions
        for index, position_id in enumerate(positions):
            response, _ = _send(
                running,
                f"r{index + 10}",
                "set_label",
                {
                    "review_id": review_id,
                    "position_id": position_id,
                    "decision": "looks_right",
                },
            )
            assert "result" in response

        response, _ = _send(running, "r80", "mark_read", {"review_id": review_id, "read": True})
        assert response["result"]["status"] == "done"  # type: ignore[index]

        response, _ = _send(
            running, "r81", "undo_label", {"review_id": review_id, "position_id": positions[0]}
        )
        assert response["result"]["status"] == "ready_to_check"  # type: ignore[index]

        response, _ = _send(running, "r82", "build_message", {"review_id": review_id})
        assert "result" in response

        response, _ = _send(
            running,
            "r83",
            "build_report",
            {
                "review_id": review_id,
                "output": str(tmp_path / "report.pdf"),
                "force": True,
                "include_notes": False,
                "format": "summary",
            },
        )
        assert "result" in response

        response, _ = _send(running, "r84", "delete_review", {"review_id": review_id})
        assert response["result"] == {"deleted": 1}
        response, _ = _send(running, "r85", "list_reviews")
        assert response["result"] == {"reviews": []}

        running.close_input()
        assert running.wait() == 0
    finally:
        running.stop()


@pytest.mark.real_only
@pytest.mark.launchers("real", "process")
def test_the_journey_without_saved_replies_stops_at_sending_closed(
    launcher: Launcher, tmp_path: Path
) -> None:
    running = launcher.start(tmp_path)
    try:
        review_id = _draft_and_confirm(running, tmp_path)
        response, _ = _send(running, "r3", "start_review", {"review_id": review_id})
        assert response["error"]["code"] == "sending_closed"  # type: ignore[index]
    finally:
        running.stop()
