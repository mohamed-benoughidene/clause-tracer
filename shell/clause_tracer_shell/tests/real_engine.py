"""The command that starts the real engine for the shell tests, on saved replies.

Input:   a temporary folder.
Output:  the command and the environment of a child engine.
Effects: writes the settings file and the saved-replies file into the folder.

The settings file and the environment are the ones of `lifecycle.engine_command`,
so the tests and the shell use one copy of that code.
"""

import os
import sys
from pathlib import Path

from clause_tracer.cli.serve.sample_replies import sample_recordings
from clause_tracer.cli.serve.saved_replies import save_saved_replies
from clause_tracer_shell.lifecycle import _process_env, _write_settings

REPO_ROOT = Path(__file__).resolve().parents[3]


def real_engine_command(folder: Path) -> tuple[list[str], dict[str, str]]:
    """The command and environment of the real engine, on saved replies."""
    _write_settings(folder, saved_replies=True)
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
    # The code of this checkout comes first, so a worktree does not import the main checkout.
    env["PYTHONPATH"] = os.pathsep.join([str(REPO_ROOT / "src"), str(REPO_ROOT)])
    return command, env
