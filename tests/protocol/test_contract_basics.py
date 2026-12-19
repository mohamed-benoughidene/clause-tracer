"""The basic protocol contract, run against the fake engine and the real one."""

from pathlib import Path

from clause_tracer.cli.serve.events_out import has_money_key
from clause_tracer.cli.serve.wire import MAX_LINE_BYTES, PROTOCOL_VERSION
from tests.protocol.conftest import SAMPLE_PASSPHRASE, make_passphrase_folder
from tests.protocol.launchers import Launcher


def _hello(version: str = PROTOCOL_VERSION, request_id: str = "r1") -> dict[str, object]:
    return {
        "protocol_version": version,
        "type": "request",
        "id": request_id,
        "method": "hello",
        "params": {"app_version": "test"},
    }


def _request(request_id: str, method: str, params: object = None) -> dict[str, object]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "type": "request",
        "id": request_id,
        "method": method,
        "params": {} if params is None else params,
    }


def _answer(ask_id: str, passphrase: str) -> dict[str, object]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "type": "answer",
        "id": ask_id,
        "result": {"passphrase": passphrase},
    }


def test_hello_returns_the_protocol_version(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        running.send(_hello())
        response, before = running.read_until_response("r1")
        assert before == []
        assert response["result"]["protocol_version"] == PROTOCOL_VERSION  # type: ignore[index]
    finally:
        running.stop()


def test_hello_must_be_first(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        running.send(_request("r1", "list_reviews"))
        response, _ = running.read_until_response("r1")
        assert response["error"] == {"code": -32600, "context": {"reason": "hello_first"}}
        assert running.wait() == 2
    finally:
        running.stop()


def test_other_first_number_is_refused_with_32001(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        running.send(_hello("2.0.0"))
        response, _ = running.read_until_response("r1")
        assert response["error"]["code"] == -32001  # type: ignore[index]
        assert running.wait() == 2
    finally:
        running.stop()


def test_other_minor_number_is_accepted(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        running.send(_hello("1.7.3"))
        response, _ = running.read_until_response("r1")
        assert response["result"]["protocol_version"] == PROTOCOL_VERSION  # type: ignore[index]
    finally:
        running.stop()


def test_a_bad_line_gets_32700_and_the_engine_goes_on(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        running.send_raw(b"not json\n")  # type: ignore[attr-defined]
        running.send(_hello())
        error = running.read()
        assert error["error"]["code"] == -32700  # type: ignore[index]
        response, _ = running.read_until_response("r1")
        assert response["id"] == "r1"
    finally:
        running.stop()


def test_a_line_over_the_limit_gets_32600_and_the_engine_goes_on(
    launcher: Launcher, tmp_path: Path
) -> None:
    running = launcher.start(tmp_path)
    try:
        running.send_raw(b"x" * (MAX_LINE_BYTES + 10) + b"\n")  # type: ignore[attr-defined]
        running.send(_hello())
        error = running.read()
        assert error["error"] == {"code": -32600, "context": {"reason": "line_too_long"}}
        response, _ = running.read_until_response("r1")
        assert response["id"] == "r1"
    finally:
        running.stop()


def test_a_message_without_a_version_gets_32600(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        running.send_raw(b'{"type":"request","id":"r1","method":"hello"}\n')  # type: ignore[attr-defined]
        error = running.read()
        assert error["error"] == {"code": -32600, "context": {"reason": "no_version"}}
    finally:
        running.stop()


def test_unknown_method_gets_32601(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        running.send(_hello())
        running.read_until_response("r1")
        running.send(_request("r2", "nope"))
        response, _ = running.read_until_response("r2")
        assert response["error"] == {"code": -32601, "context": {"method": "nope"}}
    finally:
        running.stop()


def test_params_that_are_not_an_object_get_32602(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        running.send(_hello())
        running.read_until_response("r1")
        running.send(_request("r2", "hello", []))
        response, _ = running.read_until_response("r2")
        assert response["error"] == {"code": -32602, "context": {}}
    finally:
        running.stop()


def test_every_response_has_the_version_and_the_request_id(
    launcher: Launcher, tmp_path: Path
) -> None:
    running = launcher.start(tmp_path)
    try:
        running.send(_hello())
        response, _ = running.read_until_response("r1")
        assert response["protocol_version"] == PROTOCOL_VERSION
        assert response["id"] == "r1"
    finally:
        running.stop()


def test_the_engine_exits_when_input_closes(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        running.close_input()
        assert running.wait() == 0
    finally:
        running.stop()


def test_the_engine_asks_for_the_passphrase_and_goes_on(launcher: Launcher, tmp_path: Path) -> None:
    make_passphrase_folder(tmp_path)
    running = launcher.start(tmp_path)
    try:
        running.send(_hello())
        ask = running.read()
        assert ask["type"] == "ask"
        assert ask["ask"] == "passphrase"
        running.send(_answer(str(ask["id"]), SAMPLE_PASSPHRASE))
        response, _ = running.read_until_response("r1")
        assert response["id"] == "r1"
        assert "result" in response
    finally:
        running.stop()


def test_a_wrong_passphrase_is_an_error_and_not_a_hang(launcher: Launcher, tmp_path: Path) -> None:
    make_passphrase_folder(tmp_path)
    running = launcher.start(tmp_path)
    try:
        running.send(_hello())
        ask = running.read()
        running.send(_answer(str(ask["id"]), "wrong"))
        response, _ = running.read_until_response("r1")
        assert response["error"]["code"] == "wrong_passphrase"  # type: ignore[index]
        assert running.wait() != 0
    finally:
        running.stop()


def test_no_line_holds_a_money_key(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    lines: list[dict[str, object]] = []
    try:
        running.send(_hello())
        response, before = running.read_until_response("r1")
        lines.extend(before)
        lines.append(response)
        running.send(_request("r2", "nope"))
        response, before = running.read_until_response("r2")
        lines.extend(before)
        lines.append(response)
    finally:
        running.stop()
    for line in lines:
        assert not has_money_key(line)


def test_error_context_holds_no_long_text(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    lines: list[dict[str, object]] = []
    try:
        running.send(_hello())
        running.read_until_response("r1")
        running.send(_request("r2", "n" * 100))
        response, before = running.read_until_response("r2")
        lines.extend(before)
        lines.append(response)
    finally:
        running.stop()
    for line in lines:
        error = line.get("error")
        if not isinstance(error, dict):
            continue
        for value in error.get("context", {}).values():
            if isinstance(value, str):
                assert len(value) <= 200
