"""Tests for the free check that the packaged engine reaches OpenRouter (S12D-M1-T1).

The tests use a fake engine: a small script that speaks the engine protocol. No network, no key.
"""

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

CHECK_SERVICE = Path(__file__).resolve().parents[1] / "check_service.py"

FAKE_ENGINE = r"""
import json
import os
import sys
import time

code, record_path, ask_kind = sys.argv[1], sys.argv[2], sys.argv[3]


def send(message):
    sys.stdout.write(json.dumps(message) + "\n")
    sys.stdout.flush()


def read():
    line = sys.stdin.readline()
    return json.loads(line) if line else None


def record(**values):
    with open(record_path, "w", encoding="utf-8") as file:
        json.dump(values, file)


hello = read()
if code == "hang":
    time.sleep(30)
    sys.exit(0)
if code == "stop":
    sys.exit(0)
ask_result = None
if ask_kind != "none":
    send({"type": "ask", "id": "a0", "ask": ask_kind, "params": {}})
    answer = read()
    if answer is None or answer.get("id") != "a0":
        sys.exit(3)
    ask_result = answer.get("result")
send({"type": "event", "seq": 1, "name": "noise", "body": {}})
send({"type": "response", "id": hello["id"], "result": {"store": "created"}})
request = read()
record(
    hello=hello,
    method=request["method"],
    params=request["params"],
    argv=sys.argv[4:],
    config=os.environ.get("XDG_CONFIG_HOME"),
    ask_result=ask_result,
)
if code == "accept":
    send({"type": "response", "id": request["id"], "result": {"saved": True}})
else:
    send({"type": "error", "id": request["id"], "error": {"code": code, "context": {}}})
"""


@pytest.fixture
def check_service(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    spec = importlib.util.spec_from_file_location("installer_check_service", CHECK_SERVICE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def fake(tmp_path: Path) -> Path:
    script = tmp_path / "fake_engine.py"
    script.write_text(FAKE_ENGINE, encoding="utf-8")
    return script


def _run(
    check_service: ModuleType,
    fake: Path,
    folder: Path,
    code: str,
    ask: str = "none",
    **extra: float,
) -> list[str]:
    record = folder / "record.json"
    program = [sys.executable, str(fake), code, str(record), ask]
    problems: list[str] = check_service.check_key_refused(program, folder / "work", **extra)
    return problems


def _recorded(folder: Path) -> dict[str, Any]:
    recorded: dict[str, Any] = json.loads((folder / "record.json").read_text(encoding="utf-8"))
    return recorded


def test_key_rejected_passes(check_service: ModuleType, fake: Path, tmp_path: Path) -> None:
    assert _run(check_service, fake, tmp_path, "key_rejected") == []


def test_key_rejected_after_a_new_passphrase_passes(
    check_service: ModuleType, fake: Path, tmp_path: Path
) -> None:
    assert _run(check_service, fake, tmp_path, "key_rejected", "new_passphrase") == []

    result = _recorded(tmp_path)["ask_result"]
    assert isinstance(result, dict)
    assert result["first"] == result["second"]


def test_a_passphrase_ask_is_answered(
    check_service: ModuleType, fake: Path, tmp_path: Path
) -> None:
    assert _run(check_service, fake, tmp_path, "key_rejected", "passphrase") == []

    assert "passphrase" in _recorded(tmp_path)["ask_result"]


def test_the_engine_gets_its_own_folder_and_separate_keys(
    check_service: ModuleType, fake: Path, tmp_path: Path
) -> None:
    assert _run(check_service, fake, tmp_path, "key_rejected") == []

    recorded = _recorded(tmp_path)
    assert recorded["argv"] == ["serve", "--stdio", "--separate-keys"]
    assert str(tmp_path / "work") in str(recorded["config"])
    assert recorded["hello"]["method"] == "hello"
    assert recorded["method"] == "set_key"
    assert recorded["params"] == {"key": check_service.INVENTED_KEY}
    assert check_service.INVENTED_KEY.startswith("sk-or-v1-invented")


def test_a_network_failure_is_named(check_service: ModuleType, fake: Path, tmp_path: Path) -> None:
    problems = _run(check_service, fake, tmp_path, "network_unavailable")

    assert problems == ["set_key answered network_unavailable, not key_rejected"]


def test_an_accepted_key_is_a_failure(
    check_service: ModuleType, fake: Path, tmp_path: Path
) -> None:
    problems = _run(check_service, fake, tmp_path, "accept")

    assert problems == ["set_key answered a saved key, not key_rejected"]


def test_an_engine_that_stops_is_a_failure(
    check_service: ModuleType, fake: Path, tmp_path: Path
) -> None:
    problems = _run(check_service, fake, tmp_path, "stop")

    assert problems == ["the engine stopped before it answered"]


def test_an_unknown_ask_is_a_failure(check_service: ModuleType, fake: Path, tmp_path: Path) -> None:
    problems = _run(check_service, fake, tmp_path, "key_rejected", "something_new")

    assert problems == ["the engine asked something this check cannot answer: something_new"]


def test_a_silent_engine_times_out(check_service: ModuleType, fake: Path, tmp_path: Path) -> None:
    problems = _run(check_service, fake, tmp_path, "hang", timeout=1.0)

    assert problems == ["the engine did not answer in 1.0 s"]
