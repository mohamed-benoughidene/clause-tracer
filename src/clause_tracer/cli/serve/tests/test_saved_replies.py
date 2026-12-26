"""Tests for saved replies and the gate on sending (S12A-M3-T6)."""

import argparse
import importlib.util
import io
from pathlib import Path
from typing import cast

import pytest

from clause_tracer.cli.serve import command
from clause_tracer.cli.serve.sample_replies import sample_recordings
from clause_tracer.cli.serve.saved_replies import load_saved_replies, save_saved_replies
from clause_tracer.cli.serve.streams import Protocol
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.core import (
    AiRequest,
    CallInputs,
    ConfigError,
    NetworkUnavailableError,
    PrivacyMode,
    PromptMessage,
    ReplayAiClient,
)

ROOT = Path(__file__).resolve().parents[5]
SCRIPT = ROOT / "scripts" / "make_saved_replies.py"


def test_a_request_with_no_saved_reply_fails_as_with_no_network(tmp_path: Path) -> None:
    path = tmp_path / "replies.json"
    save_saved_replies({}, path)
    request = AiRequest(
        step="judge",
        prompt_id="judge",
        prompt_version=1,
        inputs=CallInputs(call_key="1"),
        schema_id="judge",
        model="m1",
        messages=(PromptMessage(role="user", text="Hi"),),
        json_schema={},
        privacy_mode=PrivacyMode.ON,
        max_tokens=10,
    )

    with pytest.raises(NetworkUnavailableError):
        load_saved_replies(path).complete(request)


def test_round_trip_keeps_every_recording(tmp_path: Path) -> None:
    recordings = sample_recordings()
    path = tmp_path / "replies.json"

    save_saved_replies(recordings, path)
    client = load_saved_replies(path)

    assert isinstance(client, ReplayAiClient)
    assert set(client.unused_keys()) == set(recordings)


def test_missing_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as raised:
        load_saved_replies(tmp_path / "none.json")
    assert raised.value.context == {"setting": "saved_replies"}


def test_wrong_format_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "replies.json"
    path.write_text('{"format": 2, "recordings": {}}', encoding="utf-8")
    with pytest.raises(ConfigError):
        load_saved_replies(path)


def test_too_large_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "replies.json"
    with path.open("wb") as file:
        file.truncate(64 * 1024 * 1024 + 1)
    with pytest.raises(ConfigError):
        load_saved_replies(path)


def test_the_serve_parser_takes_saved_replies() -> None:
    from clause_tracer.cli.__main__ import _parser

    args = _parser().parse_args(["serve", "--stdio", "--saved-replies", "x.json"])

    assert args.saved_replies == Path("x.json")


class _CaptureSession:
    """Stand in for Session and keep the env that serve built."""

    seen: object = None

    def __init__(self, env: object, channel: object, methods: object) -> None:
        _CaptureSession.seen = env

    def run(self, reader: object) -> int:
        return 0


def _serve_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> object:
    monkeypatch.setattr(
        command,
        "take_over_streams",
        lambda: Protocol(reader=io.BytesIO(), writer=io.BytesIO()),
    )
    monkeypatch.setattr(command, "build_cli_env", lambda: make_env(tmp_path))
    monkeypatch.setattr(command, "Session", _CaptureSession)
    command.serve()
    return _CaptureSession.seen


def test_no_switch_means_no_client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    env = _serve_env(monkeypatch, tmp_path)

    assert env.ai_client is None  # type: ignore[attr-defined]


def test_there_is_no_sending_switch() -> None:
    from clause_tracer.cli.__main__ import _parser

    parser = _parser()
    groups = [action for action in parser._actions if action.dest == "command"]
    choices = cast("dict[str, argparse.ArgumentParser]", groups[0].choices)
    serve_parser = choices["serve"]
    options = {
        option
        for action in serve_parser._actions
        for option in action.option_strings
        if option not in ("-h", "--help")
    }

    assert options == {"--stdio", "--saved-replies", "--separate-keys"}


def test_script_writes_a_file_the_loader_reads(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location("make_saved_replies", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    path = tmp_path / "replies.json"

    assert module.main([str(path)]) == 0
    assert set(load_saved_replies(path).unused_keys()) == set(sample_recordings())
