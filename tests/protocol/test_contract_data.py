"""The data requests, run against the fake engine and the real one (S12A-M5)."""

import uuid
from pathlib import Path

import pytest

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
    review_id = uuid.uuid4().hex
    response = _send(
        running, "r1", "create_draft", {"review_id": review_id, "path": str(_file(tmp_path))}
    )
    assert "result" in response
    return review_id


def test_delete_review_is_safe_to_repeat(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        review_id = _draft(running, tmp_path)
        first = _send(running, "r2", "delete_review", {"review_id": review_id})
        second = _send(running, "r3", "delete_review", {"review_id": review_id})
        assert first["result"] == {"deleted": 1}
        assert second["result"] == {"deleted": 0}
    finally:
        running.stop()


def test_delete_all_of_an_empty_store_is_zero(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        response = _send(running, "r1", "delete_all")
        assert response["result"] == {"deleted": 0}
    finally:
        running.stop()


def _playbook_text() -> str:
    from clause_tracer.cli.playbook_file import playbook_file_bytes
    from clause_tracer.cli.starter import load_starter

    return playbook_file_bytes(load_starter()).decode("utf-8")


def test_playbook_round_trip(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        text = _playbook_text()
        saved = _send(running, "r1", "save_playbook", {"playbook_id": "pb-1", "file": text})
        assert saved["result"]["id"] == "pb-1"  # type: ignore[index]
        got = _send(running, "r2", "get_playbook", {"playbook_id": "pb-1"})
        assert got["result"] == {"file": text}
        listed = _send(running, "r3", "list_playbooks")
        ids = [entry["id"] for entry in listed["result"]["playbooks"]]  # type: ignore[index]
        assert "pb-1" in ids
    finally:
        running.stop()


def test_saving_a_playbook_keeps_its_customer_link(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        made = _send(running, "r1", "save_customer", {"name": "Atlas Media"})
        customer_id = made["result"]["id"]  # type: ignore[index]
        _send(running, "r2", "save_playbook", {"playbook_id": "pb-1", "file": _playbook_text()})
        _send(
            running,
            "r3",
            "link_playbook",
            {"playbook_id": "pb-1", "customer_id": customer_id},
        )
        _send(running, "r4", "save_playbook", {"playbook_id": "pb-1", "file": _playbook_text()})
        listed = _send(running, "r5", "list_playbooks")
        entries = listed["result"]["playbooks"]  # type: ignore[index]
        assert [entry["customer_id"] for entry in entries if entry["id"] == "pb-1"] == [customer_id]
    finally:
        running.stop()


def test_delete_playbook_is_safe_to_repeat(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        _send(running, "r1", "save_playbook", {"playbook_id": "pb-1", "file": _playbook_text()})
        first = _send(running, "r2", "delete_playbook", {"playbook_id": "pb-1"})
        second = _send(running, "r3", "delete_playbook", {"playbook_id": "pb-1"})
        assert first["result"] == {}
        assert second["result"] == {}
    finally:
        running.stop()


def test_customer_round_trip(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        made = _send(running, "r1", "save_customer", {"name": "Atlas Media"})
        customer_id = made["result"]["id"]  # type: ignore[index]
        listed = _send(running, "r2", "list_customers")
        assert [entry["id"] for entry in listed["result"]["customers"]] == [customer_id]  # type: ignore[index]
        renamed = _send(
            running, "r3", "save_customer", {"name": "Atlas Media Ltd", "customer_id": customer_id}
        )
        assert renamed["result"]["name"] == "Atlas Media Ltd"  # type: ignore[index]
    finally:
        running.stop()


def test_delete_customer_is_safe_to_repeat(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        made = _send(running, "r1", "save_customer", {"name": "Atlas Media"})
        customer_id = made["result"]["id"]  # type: ignore[index]
        first = _send(running, "r2", "delete_customer", {"customer_id": customer_id})
        second = _send(running, "r3", "delete_customer", {"customer_id": customer_id})
        assert first["result"] == {"unlinked": 0}
        assert second["result"] == {"unlinked": 0}
    finally:
        running.stop()


def test_settings_round_trip(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        before = _send(running, "r1", "get_settings")
        assert "theme" in before["result"]["settings"]  # type: ignore[index]
        changed = _send(running, "r2", "set_settings", {"theme": "dark", "text_size": 150})
        assert changed["result"]["settings"]["theme"] == "dark"  # type: ignore[index]
        after = _send(running, "r3", "get_settings")
        assert after["result"]["settings"]["theme"] == "dark"  # type: ignore[index]
        assert after["result"]["settings"]["text_size"] == 150  # type: ignore[index]
    finally:
        running.stop()


@pytest.mark.real_only
@pytest.mark.launchers("fake", "real")
def test_theme_and_text_size_are_kept_after_a_restart(launcher: Launcher, tmp_path: Path) -> None:
    first = launcher.start(tmp_path)
    try:
        _hello(first)
        _send(first, "r1", "set_settings", {"theme": "light", "text_size": 125})
    finally:
        first.stop()
    second = launcher.start(tmp_path)
    try:
        _hello(second)
        after = _send(second, "r1", "get_settings")
        assert after["result"]["settings"]["theme"] == "light"  # type: ignore[index]
        assert after["result"]["settings"]["text_size"] == 125  # type: ignore[index]
    finally:
        second.stop()


def test_preview_is_zero_for_an_empty_store(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        response = _send(running, "r1", "auto_delete_preview", {"days": 30})
        assert response["result"] == {"days": 30, "would_delete": 0}
    finally:
        running.stop()


def test_key_never_comes_back_in_any_line(launcher: Launcher, tmp_path: Path) -> None:
    canary = "sk-or-v1-canary-3333333333333333"
    running = launcher.start(tmp_path)
    seen: list[str] = []
    try:
        _hello(running)
        running.send(_request("r1", "set_key", {"key": canary}))
        first, others = running.read_until_response("r1")
        seen.extend(str(one) for one in others)
        seen.append(str(first))
        running.send(_request("r2", "check_key"))
        second, others = running.read_until_response("r2")
        seen.extend(str(one) for one in others)
        seen.append(str(second))
    finally:
        running.stop()
    assert all(canary not in line for line in seen)


def test_a_key_is_saved_then_removed(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        _send(running, "r1", "set_key", {"key": "sk-or-v1-invented"})
        assert _send(running, "r2", "get_settings")["result"]["has_key"] is True
        assert _send(running, "r3", "remove_key")["result"] == {"removed": True}
        assert _send(running, "r4", "get_settings")["result"]["has_key"] is False
    finally:
        running.stop()


def test_delete_everything_answers_then_the_engine_ends(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        assert _send(running, "r1", "delete_everything")["result"] == {"deleted": True}
        assert running.wait() == 0
    finally:
        running.stop()
    assert not (tmp_path / "data").exists()
