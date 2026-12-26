"""Tests for the one program of the installed app (S12C-M1-T7)."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ENTRY = Path(__file__).resolve().parents[1] / "entry.py"


@pytest.fixture
def entry() -> ModuleType:
    spec = importlib.util.spec_from_file_location("installer_entry", ENTRY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _parts(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, list[str]]]:
    """Put stand-ins for the engine, the window and the deletion, and give the calls they get."""
    calls: list[tuple[str, list[str]]] = []

    def engine(argv: list[str]) -> int:
        calls.append(("engine", argv))
        return 3

    def window(argv: list[str]) -> int:
        calls.append(("window", argv))
        return 4

    def erase(argv: list[str]) -> int:
        calls.append(("erase", argv))
        return 5

    monkeypatch.setattr("clause_tracer.cli.erase_command.main", erase)
    monkeypatch.setattr("clause_tracer.cli.__main__.main", engine)
    monkeypatch.setattr("clause_tracer_shell.app.main", window)
    return calls


@pytest.mark.parametrize(
    ("argv", "part", "code"),
    [
        (["serve", "--stdio"], "engine", 3),
        (["--read-child", "--name=a.pdf"], "engine", 3),
        (["delete-everything", "--yes"], "erase", 5),
        ([], "window", 4),
        (["--saved-replies", "r.json"], "window", 4),
        (["--data-dir", "serve"], "window", 4),
    ],
)
def test_the_first_word_picks_the_part(
    entry: ModuleType, monkeypatch: pytest.MonkeyPatch, argv: list[str], part: str, code: int
) -> None:
    calls = _parts(monkeypatch)

    assert entry.main(argv) == code
    assert calls == [(part, argv)]


def test_every_webview2_setting_goes(entry: ModuleType) -> None:
    env = {
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": "--remote-debugging-port=9333",
        "webview2_user_data_folder": "x",
        "PATH": "p",
    }

    entry.drop_webview2_settings(env)

    assert env == {"PATH": "p"}


def test_gtk_comes_from_the_system(entry: ModuleType) -> None:
    env = {
        "GI_TYPELIB_PATH": "/opt/app/_internal/gi_typelibs",
        "GST_PLUGIN_PATH": "/opt/app/_internal",
        "XDG_DATA_DIRS": "/opt/app/_internal/share:/home/me/share:/usr/share",
        "LD_LIBRARY_PATH": "/opt/app/_internal",
        "LD_LIBRARY_PATH_ORIG": "/home/me/lib",
    }

    entry.use_system_gtk(env, "/opt/app/_internal")

    assert env == {"XDG_DATA_DIRS": "/home/me/share:/usr/share", "LD_LIBRARY_PATH": "/home/me/lib"}


def test_an_empty_environment_gets_the_system_folders(entry: ModuleType) -> None:
    env = {"LD_LIBRARY_PATH": "/opt/app/_internal"}

    entry.use_system_gtk(env, "/opt/app/_internal")

    assert env == {"XDG_DATA_DIRS": "/usr/local/share:/usr/share"}


def test_missing_streams_are_filled(entry: ModuleType, monkeypatch: Any) -> None:
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)

    entry.fill_missing_streams()

    print("this must not fail")
    print("nor this", file=sys.stderr)
    assert sys.stdout is not None and sys.stderr is not None
