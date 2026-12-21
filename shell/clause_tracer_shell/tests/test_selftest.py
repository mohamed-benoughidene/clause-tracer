"""Tests for the self test that the real-window test drives through the bridge (S12B-M8-T4)."""

import json
from pathlib import Path
from typing import Any, cast

import pytest

from clause_tracer_shell import selftest
from clause_tracer_shell.api import Api


class FakeApi:
    """A stand-in for the bridge facade: it keeps the same shapes as the engine's answers."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, object]]] = []
        self.started = False
        self.positions_asked: list[int] = []
        self.checked = 0

    def call(self, method: str, params: dict[str, object]) -> dict[str, Any]:
        self.calls.append((method, params))
        if method == "create_draft":
            path = Path(str(params["path"]))
            if not path.is_file():
                return {"ok": False, "error": {"code": "not_found", "context": {}}}
            return {"ok": True, "result": {"review_id": params["review_id"]}}
        if method == "update_draft":
            return {"ok": True, "result": {"status": "ready_to_check"}}
        if method == "start_review":
            self.started = True
            return {"ok": True, "result": {}}
        if method == "get_review_view":
            positions = [{"position_id": "1"}, {"position_id": "2"}]
            view = {"positions": positions, "total": 2, "checked": self.checked}
            return {"ok": True, "result": {"view": view}}
        if method == "set_label":
            self.checked += 1
            return {"ok": True, "result": {}}
        return {"ok": False, "error": {"code": "unknown_method", "context": {"method": method}}}

    def next_events(self, after: int) -> dict[str, object]:
        self.positions_asked.append(after)
        if self.started and len(self.positions_asked) == 1:
            return {
                "events": [{"seq": 1, "event": "progress"}, {"seq": 2, "event": "review_ready"}],
                "last": 2,
            }
        return {"events": [], "last": after}


def _contract(tmp_path: Path) -> Path:
    path = tmp_path / "contract.txt"
    path.write_bytes(b"Development Services Agreement")
    return path


def _result(tmp_path: Path) -> dict[str, object]:
    value: object = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def test_selftest_runs_the_journey_on_the_fake_engine(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("CT_SHELL_SELFTEST_OUT", str(tmp_path / "result.json"))
    monkeypatch.setenv("CT_SHELL_SELFTEST_CONTRACT", str(_contract(tmp_path)))
    api = FakeApi()

    selftest.run(cast(Api, api))

    assert _result(tmp_path) == {"ok": True}
    methods = [method for method, _params in api.calls]
    assert methods[:3] == ["create_draft", "update_draft", "start_review"]
    assert methods.count("set_label") == 2
    assert api.positions_asked[0] == 0


def test_selftest_is_ignored_without_saved_replies(monkeypatch: Any) -> None:
    monkeypatch.setenv("CT_SHELL_SELFTEST", "1")

    assert selftest.enabled(None) is False
    assert selftest.enabled(Path("replies.json")) is True

    monkeypatch.delenv("CT_SHELL_SELFTEST")
    assert selftest.enabled(Path("replies.json")) is False


def test_selftest_writes_the_result_file(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("CT_SHELL_SELFTEST_OUT", str(tmp_path / "result.json"))
    monkeypatch.setenv("CT_SHELL_SELFTEST_CONTRACT", str(tmp_path / "missing.txt"))

    selftest.run(cast(Api, FakeApi()))

    result = _result(tmp_path)
    assert result["ok"] is False
    assert "error" in result


def test_write_failure_writes_the_result_and_closes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "result.json"
    monkeypatch.setenv("CT_SHELL_SELFTEST_OUT", str(out))
    closed: list[bool] = []

    selftest.write_failure("no address", lambda: closed.append(True))

    assert json.loads(out.read_text(encoding="utf-8")) == {"ok": False, "error": "no address"}
    assert closed == [True]


def test_write_failure_survives_a_close_that_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "result.json"
    monkeypatch.setenv("CT_SHELL_SELFTEST_OUT", str(out))

    def broken() -> None:
        raise RuntimeError("no window")

    selftest.write_failure("no address", broken)

    assert json.loads(out.read_text(encoding="utf-8"))["ok"] is False


def test_answer_for_the_asks_of_the_engine() -> None:
    assert selftest.answer_for({"event": "ask_passphrase"}) == {
        "passphrase": selftest.TEST_PASSPHRASE
    }
    assert selftest.answer_for({"event": "ask_new_passphrase"}) == {
        "first": selftest.TEST_PASSPHRASE,
        "second": selftest.TEST_PASSPHRASE,
    }
    assert selftest.answer_for({"event": "ask_yes_no"}) == {"yes": True}
    assert selftest.answer_for({"event": "review_ready"}) is None
