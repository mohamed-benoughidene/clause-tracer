"""The `serve --stdio` command (S12A-M2-T7).

Input:   the command environment, or None to build the real one.
Output:  the exit code of the session.
Effects: takes over the process streams, then runs the engine session.
"""

import dataclasses
import os
from pathlib import Path

from clause_tracer.adapters.keyring import SEPARATE_SERVICE_PREFIX
from clause_tracer.cli._wiring import build_cli_env
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.logs import LOG_DIR_NAME, LOG_FILE_NAME
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.methods import METHODS
from clause_tracer.cli.serve.saved_replies import load_saved_replies
from clause_tracer.cli.serve.session import Session
from clause_tracer.cli.serve.streams import take_over_streams
from clause_tracer.cli.settings_file import load_settings
from clause_tracer.core import CallInputs

_STRAY_PRINT = "CLAUSE_TRACER_TEST_STRAY_PRINT"
_WRITING_STEPS = ("rewrite", "message_rewrite")


def _with_writing_inputs(env: CliEnv) -> CliEnv:
    """The env whose store can read back the AI records of the writing steps."""

    extra = {name: CallInputs for name in _WRITING_STEPS if name not in env.input_classes}
    if not extra:
        return env
    return dataclasses.replace(env, input_classes={**env.input_classes, **extra})


def serve(
    env: CliEnv | None = None, *, saved_replies: Path | None = None, separate_keys: bool = False
) -> int:
    """Run the engine over standard input and output.

    `--saved-replies` gives a client that only replays, and the engine never sends with it. Without
    it, the engine sends with the key saved in the password store. `--separate-keys` is for a data
    folder of its own: its keys never touch the ones of the person's real reviews.
    """

    protocol = take_over_streams()
    chosen = env if env is not None else build_cli_env()
    chosen = _with_writing_inputs(chosen)
    if separate_keys:
        chosen = dataclasses.replace(chosen, password_prefix=SEPARATE_SERVICE_PREFIX)
    if saved_replies is not None:
        chosen = dataclasses.replace(chosen, ai_client=load_saved_replies(saved_replies))
    stray = _stray_print_hook()
    if stray:
        print("stray")
        os.write(1, b"stray fd\n")
    channel = Channel(protocol.writer)
    code = int(Session(env=chosen, channel=channel, methods=METHODS).run(protocol.reader))
    if stray:
        _write_to_log(chosen, "stray hook ran")
    return code


def _stray_print_hook() -> bool:
    """True only in a test that asks for a stray print (never in a real run)."""

    asked = os.environ.get(_STRAY_PRINT) == "1"
    under_test = "PYTEST_CURRENT_TEST" in os.environ
    return asked and under_test


def _write_to_log(env: CliEnv, text: str) -> None:
    data_dir = Path(load_settings(env.settings_path).data_dir)
    log = data_dir / LOG_DIR_NAME / LOG_FILE_NAME
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as file:
        file.write(text + "\n")
