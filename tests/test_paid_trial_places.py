"""The paid test keeps its data where the app looks for it with the same `--data-dir` (S12D-M4-T2).

`src` cannot import the shell, so the places stand in both. This test compares them through the
environment that the shell gives its engine, and the place functions of the engine itself.
"""

import json
import sys
from pathlib import Path

import pytest

from clause_tracer.adapters.keyring import SEPARATE_SERVICE_PREFIX
from clause_tracer.cli.paid_trial import trial_places
from clause_tracer.cli.settings_file import default_data_dir, settings_path
from clause_tracer_shell.lifecycle import engine_command


@pytest.mark.parametrize("system", ["linux", "win32"])
def test_the_paid_test_uses_the_places_of_the_app(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, system: str
) -> None:
    monkeypatch.setattr(sys, "platform", system)
    command, env = engine_command(None, tmp_path)
    assert env is not None
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(name, env[name])

    places = trial_places(tmp_path)

    assert places.settings_path == settings_path()
    assert places.default_data_dir == default_data_dir()
    saved = json.loads(places.settings_path.read_text(encoding="utf-8"))
    assert saved["data_dir"] == str(places.data_dir)
    # The app reads the key under the separate prefix, and so does the paid test.
    assert "--separate-keys" in command
    assert SEPARATE_SERVICE_PREFIX == "clause-tracer-separate"
