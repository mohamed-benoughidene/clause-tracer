"""The lifecycle: a window that dies, a crash, and one engine for each folder (S12A-M6-T2)."""

import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.serve.wire import PROTOCOL_VERSION
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT
from tests.protocol.conftest import SAMPLE_PASSPHRASE, make_passphrase_folder
from tests.protocol.launchers import Launcher, Running, _process_env

SLOW_AI_MS = "CLAUSE_TRACER_TEST_SLOW_AI_MS"


def _request(request_id: str, method: str, params: object = None) -> dict[str, object]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "type": "request",
        "id": request_id,
        "method": method,
        "params": {} if params is None else params,
    }


def _answer(ask_id: str) -> dict[str, object]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "type": "answer",
        "id": ask_id,
        "result": {"passphrase": SAMPLE_PASSPHRASE},
    }


def _hello(running: Running) -> dict[str, object]:
    running.send(_request("r0", "hello", {"app_version": "test"}))
    while True:
        line = running.read()
        if line.get("type") == "ask" and line.get("ask") == "passphrase":
            running.send(_answer(str(line["id"])))
            continue
        assert line.get("id") == "r0"
        return line


def _send(
    running: Running, request_id: str, method: str, params: object = None
) -> tuple[dict[str, object], list[dict[str, object]]]:
    running.send(_request(request_id, method, params))
    return running.read_until_response(request_id)


def _file(tmp_path: Path) -> Path:
    path = tmp_path / "contract.txt"
    path.write_bytes(SAMPLE_CONTRACT.read_bytes())
    return path


def _draft_and_confirm(running: Running, tmp_path: Path) -> str:
    _hello(running)
    review_id = uuid.uuid4().hex
    response, _ = _send(
        running, "r1", "create_draft", {"review_id": review_id, "path": str(_file(tmp_path))}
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


def _wait_for_running(running: Running, review_id: str) -> None:
    """Wait until the sent run has set the review to Running."""

    for index in range(200):
        response, _ = _send(running, f"p{index}", "get_review", {"review_id": review_id})
        review = response["result"]["review"]  # type: ignore[index]
        if review["row"]["status"] == "running":
            return
    raise AssertionError("the run did not start")


def _events_until(running: Running, name: str, seen: list[dict[str, object]]) -> None:
    events = [one for one in seen if one.get("type") == "event"]
    while not any(event.get("event") == name for event in events):
        line = running.read(timeout=60)
        if line.get("type") == "event":
            events.append(line)


@pytest.mark.launchers("process")
def test_killing_the_window_mid_run_leaves_an_interrupted_review(
    launcher: Launcher, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_passphrase_folder(tmp_path)
    monkeypatch.setenv(SLOW_AI_MS, "300")
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _draft_and_confirm(running, tmp_path)
        response, _ = _send(running, "r3", "start_review", {"review_id": review_id})
        assert response["result"] == {"started": True}
        _wait_for_running(running, review_id)
        running.close_input()
        assert running.wait(timeout=15) == ExitCode.OK
    finally:
        running.stop()

    monkeypatch.delenv(SLOW_AI_MS)
    again = launcher.start(tmp_path, saved_replies=True)
    try:
        _hello(again)
        response, _ = _send(again, "r1", "get_review", {"review_id": review_id})
        review = response["result"]["review"]  # type: ignore[index]
        assert review["row"]["status"] == "interrupted"

        response, others = _send(again, "r2", "resume_review", {"review_id": review_id})
        assert response["result"] == {"started": True}
        _events_until(again, "review_ready", others)
    finally:
        again.stop()


@pytest.mark.launchers("process")
def test_killing_the_engine_hard_leaves_a_review_the_next_start_interrupts(
    launcher: Launcher, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_passphrase_folder(tmp_path)
    monkeypatch.setenv(SLOW_AI_MS, "300")
    running = launcher.start(tmp_path, saved_replies=True)
    try:
        review_id = _draft_and_confirm(running, tmp_path)
        response, _ = _send(running, "r3", "start_review", {"review_id": review_id})
        assert response["result"] == {"started": True}
        _wait_for_running(running, review_id)
        running.kill()  # type: ignore[attr-defined]
        running.wait(timeout=15)
    finally:
        running.stop()

    monkeypatch.delenv(SLOW_AI_MS)
    again = launcher.start(tmp_path)
    try:
        _hello(again)
        response, _ = _send(again, "r1", "get_review", {"review_id": review_id})
        review = response["result"]["review"]  # type: ignore[index]
        assert review["row"]["status"] == "interrupted"
    finally:
        again.stop()


@pytest.mark.launchers("process")
def test_a_second_engine_on_the_same_folder_is_engine_busy(
    launcher: Launcher, tmp_path: Path
) -> None:
    make_passphrase_folder(tmp_path)
    first = launcher.start(tmp_path)
    second = launcher.start(tmp_path)
    try:
        _hello(first)
        second.send(_request("r0", "hello", {"app_version": "test"}))
        response, _ = second.read_until_response("r0")
        assert response["error"]["code"] == "engine_busy"  # type: ignore[index]

        response, _ = _send(first, "r1", "list_reviews")
        assert "result" in response
    finally:
        second.stop()
        first.stop()


@pytest.mark.launchers("process")
def test_the_cli_says_engine_busy_while_the_app_is_open(launcher: Launcher, tmp_path: Path) -> None:
    make_passphrase_folder(tmp_path)
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        result = subprocess.run(
            [sys.executable, "-m", "clause_tracer.cli", "list"],
            capture_output=True,
            env=_process_env(tmp_path),
            timeout=60,
        )
        assert result.returncode == ExitCode.LOCAL
    finally:
        running.stop()
