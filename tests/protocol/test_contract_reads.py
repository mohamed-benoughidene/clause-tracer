"""The read requests, run against the fake engine and the real one (S12A-M3-T4)."""

from pathlib import Path

from clause_tracer.cli.serve.wire import PROTOCOL_VERSION
from tests.protocol.launchers import Launcher


def _request(request_id: str, method: str, params: object = None) -> dict[str, object]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "type": "request",
        "id": request_id,
        "method": method,
        "params": {} if params is None else params,
    }


def _hello(running: object) -> None:
    running.send(  # type: ignore[attr-defined]
        _request("r0", "hello", {"app_version": "test"})
    )
    running.read_until_response("r0")  # type: ignore[attr-defined]


def test_list_reviews_of_an_empty_store(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        running.send(_request("r1", "list_reviews"))
        response, _ = running.read_until_response("r1")
        assert response["result"] == {"reviews": []}
    finally:
        running.stop()


def test_nothing_was_auto_deleted_in_a_new_store(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        running.send(_request("r1", "get_auto_deleted"))
        asked, _ = running.read_until_response("r1")
        running.send(_request("r2", "dismiss_auto_deleted"))
        dismissed, _ = running.read_until_response("r2")
        assert asked["result"] == {"count": 0, "days": None}
        assert dismissed["result"] == {}
    finally:
        running.stop()


def test_get_review_that_does_not_exist_is_review_not_found(
    launcher: Launcher, tmp_path: Path
) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        running.send(_request("r1", "get_review", {"review_id": "a" * 32}))
        response, _ = running.read_until_response("r1")
        assert response["error"]["code"] == "review_not_found"  # type: ignore[index]
    finally:
        running.stop()


def test_get_review_with_a_bad_id_is_32602(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        running.send(_request("r1", "get_review", {"review_id": "nope"}))
        response, _ = running.read_until_response("r1")
        assert response["error"] == {"code": -32602, "context": {"field": "review_id"}}
    finally:
        running.stop()
