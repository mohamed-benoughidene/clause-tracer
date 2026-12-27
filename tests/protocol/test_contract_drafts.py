"""The draft requests, run against the fake engine and the real one (S12A-M3-T7)."""

import uuid
from pathlib import Path

from clause_tracer.cli.serve.wire import PROTOCOL_VERSION
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT
from clause_tracer.ingest import read_file, split_clauses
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


def _create(running: object, review_id: str, path: Path) -> dict[str, object]:
    running.send(  # type: ignore[attr-defined]
        _request("r1", "create_draft", {"review_id": review_id, "path": str(path)})
    )
    response, _ = running.read_until_response("r1")  # type: ignore[attr-defined]
    return response  # type: ignore[return-value]


def test_create_draft_is_safe_to_repeat(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        review_id = uuid.uuid4().hex
        first = _create(running, review_id, _file(tmp_path))
        second = _create(running, review_id, _file(tmp_path))
        assert first == second
    finally:
        running.stop()


def test_create_draft_result_has_the_counts(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        response = _create(running, uuid.uuid4().hex, _file(tmp_path))
        result = response["result"]
        assert isinstance(result, dict)
        assert {"review_id", "status", "clauses", "items", "warnings"} <= set(result)
    finally:
        running.stop()


def test_create_draft_from_text_on_fake_and_real(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        text = SAMPLE_CONTRACT.read_text(encoding="utf-8")
        running.send(_request("r1", "create_draft", {"review_id": uuid.uuid4().hex, "text": text}))
        response, _ = running.read_until_response("r1")
        result = response["result"]
        assert isinstance(result, dict)
        assert result["clauses"] > 0  # type: ignore[operator]
    finally:
        running.stop()


def test_update_draft_refuses_a_missing_review_with_review_not_found(
    launcher: Launcher, tmp_path: Path
) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        running.send(_request("r1", "update_draft", {"review_id": uuid.uuid4().hex}))
        response, _ = running.read_until_response("r1")
        assert response["error"]["code"] == "review_not_found"  # type: ignore[index]
    finally:
        running.stop()


def _a_split_offset() -> int:
    data = SAMPLE_CONTRACT.read_bytes()
    document = read_file(data, name=SAMPLE_CONTRACT.name)
    clauses = split_clauses(document)
    return clauses[0].span.start + 1


def test_clause_fix_changes_the_counts(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        review_id = uuid.uuid4().hex
        first = _create(running, review_id, _file(tmp_path))
        before = first["result"]
        assert isinstance(before, dict)
        running.send(
            _request(
                "r2",
                "update_draft",
                {
                    "review_id": review_id,
                    "clause_fixes": [{"kind": "split", "offset": _a_split_offset()}],
                },
            )
        )
        response, _ = running.read_until_response("r2")
        after = response["result"]
        assert isinstance(after, dict)
        assert after["clauses"] == before["clauses"] + 1  # type: ignore[operator]
    finally:
        running.stop()


def test_a_draft_carries_what_the_check_screens_need(launcher: Launcher, tmp_path: Path) -> None:
    running = launcher.start(tmp_path)
    try:
        _hello(running)
        review_id = uuid.uuid4().hex
        _create(running, review_id, _file(tmp_path))
        running.send(_request("r2", "get_review", {"review_id": review_id}))
        response, _ = running.read_until_response("r2")
        help_: dict[str, object] = response["result"]["review"]["draft"]  # type: ignore[index]
        assert help_.pop("parties") == {
            "source": "contract",
            "parties": [
                {
                    "name": "Brightline Studio Ltd",
                    "address": "14 Harbour Street, Leeds LS1 4AB",
                    "yours": False,
                    "role": "the Agency",
                    "name_found": True,
                    "address_found": True,
                },
                {
                    "name": "Karim Benali",
                    "address": "27 Rue Didouche Mourad, Algiers 16000, Algeria",
                    "yours": False,
                    "role": "the Developer",
                    "name_found": True,
                    "address_found": True,
                },
            ],
        }
        assert help_ == {"cut_boxes": [], "last_fix": None, "kept_rows": []}
    finally:
        running.stop()
