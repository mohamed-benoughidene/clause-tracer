"""The run requests, run against the fake engine and the real one (S12A-M3-T8)."""

import uuid
from pathlib import Path

from clause_tracer.cli.serve.wire import PROTOCOL_VERSION
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT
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
    running.send(_request("r0", "hello", {"app_version": "test"}))  # type: ignore[attr-defined]
    running.read_until_response("r0")  # type: ignore[attr-defined]


def _file(tmp_path: Path) -> Path:
    path = tmp_path / "contract.txt"
    path.write_bytes(SAMPLE_CONTRACT.read_bytes())
    return path


def test_start_review_without_replies_is_sending_closed(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        review_id = uuid.uuid4().hex
        running.send(
            _request(
                "r1",
                "create_draft",
                {
                    "review_id": review_id,
                    "path": str(_file(tmp_path)),
                    "parties": [{"name": "Zebulon Quillfeather", "address": None, "yours": True}],
                },
            )
        )
        running.read_until_response("r1")
        running.send(_request("r2", "update_draft", {"review_id": review_id, "confirm": True}))
        running.read_until_response("r2")
        running.send(_request("r3", "start_review", {"review_id": review_id}))
        response, _ = running.read_until_response("r3")

        assert response["error"]["code"] == "sending_closed"  # type: ignore[index]
    finally:
        running.stop()
