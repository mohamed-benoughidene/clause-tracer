"""The command that starts the real engine for the shell tests, on saved replies.

Input:   a temporary folder.
Output:  the command and the environment of a child engine.
Effects: writes the settings file and the saved-replies file into the folder.

The settings file and the environment copy `ProcessLauncher.start` and its two
helpers in `tests/protocol/launchers.py`; this module does not import that
private helper.
"""

import json
import os
import sys
from pathlib import Path

from clause_tracer.cli.serve.sample_replies import sample_recordings
from clause_tracer.cli.serve.saved_replies import save_saved_replies

REPO_ROOT = Path(__file__).resolve().parents[3]


def _settings_path(folder: Path) -> Path:
    if sys.platform == "win32":
        return folder / "config" / "Clause Tracer" / "settings.json"
    return folder / "config" / "clause-tracer" / "settings.json"


def _process_env(folder: Path) -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "XDG_CONFIG_HOME": str(folder / "config"),
            "XDG_DATA_HOME": str(folder),
            "APPDATA": str(folder / "config"),
            "LOCALAPPDATA": str(folder),
        }
    )
    return env


def _write_settings(folder: Path) -> None:
    path = _settings_path(folder)
    kept = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data = {"default_model": "m1", "data_dir": str(folder / "data"), **kept}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def real_engine_command(folder: Path) -> tuple[list[str], dict[str, str]]:
    """The command and environment of the real engine, on saved replies."""
    _write_settings(folder)
    saved_replies_path = folder / "saved-replies.json"
    save_saved_replies(sample_recordings(), saved_replies_path)
    command = [
        sys.executable,
        "-m",
        "tests.protocol.child_engine",
        str(folder),
        str(saved_replies_path),
    ]
    env = _process_env(folder)
    env["PYTHONPATH"] = str(REPO_ROOT)
    return command, env
