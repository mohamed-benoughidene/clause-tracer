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


def test_rewrite_without_replies_is_no_key(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        review_id = _draft(running, tmp_path)
        response = _send(
            running,
            "r2",
            "rewrite_clause",
            {"review_id": review_id, "clause_id": "1", "instruction": "Make it shorter."},
        )
        assert response["error"]["code"] == "no_key"  # type: ignore[index]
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


def test_rebuilt_after_set_label(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _ready_review(running, tmp_path)
        _send(running, "r10", "get_message", {"review_id": review_id})
        review = _send(running, "r11", "get_review", {"review_id": review_id})
        result = review["result"]
        assert isinstance(result, dict)
        inner = result["review"]
        assert isinstance(inner, dict)
        snapshot = inner["playbook_snapshot"]
        assert isinstance(snapshot, dict)
        positions = snapshot["positions"]
        assert isinstance(positions, list)
        position_id = str(positions[0]["id"])
        _send(
            running,
            "r12",
            "set_label",
            {
                "review_id": review_id,
                "position_id": position_id,
                "decision": "changed",
                "your_label": "walk_away",
            },
        )
        kept = _send(running, "r13", "get_message", {"review_id": review_id})
        assert kept["result"]["rebuilt"] is False  # type: ignore[index]
        changed = _send(running, "r14", "build_message", {"review_id": review_id, "tone": "formal"})
        assert changed["result"]["rebuilt"] is True  # type: ignore[index]
    finally:
        running.stop()


def _items(running: Running, review_id: str) -> list[dict[str, object]]:
    response = _send(running, "r20", "get_message", {"review_id": review_id})
    result = response["result"]
    assert isinstance(result, dict)
    items = result["items"]
    assert isinstance(items, list)
    return items


def test_items_hold_each_listed_key(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _ready_review(running, tmp_path)
        items = _items(running, review_id)
        keys = [item["key"] for item in items]
        assert keys
        assert len(keys) == len(set(keys))
        for item in items:
            assert set(item) == {
                "key",
                "kind",
                "position_id",
                "clause_id",
                "clause_number",
                "document",
                "topic",
                "level",
            }
    finally:
        running.stop()


def test_items_leave_out_preferred_labels(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _ready_review(running, tmp_path)
        for item in _items(running, review_id):
            assert item["kind"] == "suggestion" or item["level"] != "preferred"
    finally:
        running.stop()


def test_every_item_key_is_accepted_as_a_tick(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _ready_review(running, tmp_path)
        ticks = [item["key"] for item in _items(running, review_id)]
        response = _send(running, "r21", "build_message", {"review_id": review_id, "ticks": ticks})
        assert "result" in response
    finally:
        running.stop()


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


def test_a_typed_wording_is_saved_only_once_it_is_used(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _ready_review(running, tmp_path)
        clause = {"review_id": review_id, "clause_id": "5.5"}
        early = _send(running, "r20", "use_suggestion", clause)
        edited = _send(running, "r21", "edit_suggestion", {**clause, "text": "No costs are due."})
        used = _send(running, "r22", "use_suggestion", clause)
        again = _send(running, "r23", "use_suggestion", clause)
        assert early["error"]["code"] == "suggestion_gone"  # type: ignore[index]
        assert edited["result"]["result"] == "rewritten"  # type: ignore[index]
        assert "suggestion" in used["result"]  # type: ignore[operator]
        assert again["error"]["code"] == "suggestion_gone"  # type: ignore[index]
    finally:
        running.stop()


def test_write_new_clause_without_replies_is_no_key(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        review_id = _draft(running, tmp_path)
        response = _send(
            running, "r2", "write_new_clause", {"review_id": review_id, "position_id": "p1"}
        )
        assert response["error"]["code"] == "no_key"  # type: ignore[index]
    finally:
        running.stop()


def test_use_new_clause_with_nothing_pending_is_gone(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        review_id = _draft(running, tmp_path)
        response = _send(
            running, "r2", "use_new_clause", {"review_id": review_id, "position_id": "p1"}
        )
        assert response["error"]["code"] == "new_clause_gone"  # type: ignore[index]
    finally:
        running.stop()


def test_discard_new_clause_is_safe_to_repeat(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        review_id = _draft(running, tmp_path)
        first = _send(
            running, "r2", "discard_new_clause", {"review_id": review_id, "position_id": "p1"}
        )
        second = _send(
            running, "r3", "discard_new_clause", {"review_id": review_id, "position_id": "p1"}
        )
        assert first["result"] == {}
        assert second["result"] == {}
    finally:
        running.stop()
