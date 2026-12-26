"""The composition root: the one place that builds adapters (S6-M4-T15).

ADR 0005 keeps adapters out of the rules. `cli` builds them here and
passes them in.
"""

import dataclasses
import io
import sys
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import TextIO

from clause_tracer.cli.child_runner import read_file_in_child
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.events import EventSink
from clause_tracer.cli.keys import terminal_passphrase, terminal_yes_no
from clause_tracer.cli.pipeline import production_input_classes
from clause_tracer.cli.runner import RunDeps
from clause_tracer.cli.settings_file import default_data_dir, fixed_settings, settings_path
from clause_tracer.core import AiClient, Clock, RecordId, ReviewStore, Settings


class SystemClock:
    """The real clock: the current time, timezone-aware and in UTC."""

    def now(self) -> datetime:
        """Return the current time."""

        return datetime.now(UTC)


class CancelFlag:
    """One run's cancel switch; a cancel names one review (N16)."""

    def __init__(self) -> None:
        self._event = threading.Event()

    def set(self) -> None:
        """Ask the run to stop."""

        self._event.set()

    def __call__(self) -> bool:
        """Report whether the run was asked to stop."""

        return self._event.is_set()


def new_record_id() -> RecordId:
    """A new record id, unique across every review."""

    return RecordId(uuid.uuid4().hex)


def build_run_deps(
    *,
    store: ReviewStore,
    settings: Settings,
    events: EventSink,
    ai_client: AiClient | None,
    clock: Clock | None = None,
) -> RunDeps:
    """The runner's dependencies, with the real clock and new ids unless given."""

    return RunDeps(
        store=store,
        clock=clock or SystemClock(),
        events=events,
        get_settings=fixed_settings(settings),
        ai_client=ai_client,
        new_record_id=new_record_id,
    )


def read_line(prompt: str) -> str | None:
    """Read one typed line, and show the prompt only on a terminal.

    Input:   the prompt text.
    Output:  the line without its line ending, or None at the end of input.
    Effects: writes the prompt to standard error on a terminal; reads standard input.
    """

    if sys.stdin.isatty():
        sys.stderr.write(prompt)
        sys.stderr.flush()
    line = sys.stdin.readline()
    if line == "":
        return None
    return line.rstrip("\r\n")


def live_ai_client(key: Callable[[], str]) -> AiClient:
    """The real AI client. The key is read at each call, and a cancel ends a pause (ADR 0005).

    Only `build_cli_env` gives this factory. `--saved-replies` gives its own client first,
    so this one is never built while saved replies are given.
    """

    from clause_tracer.adapters.openrouter import OpenRouterClient
    from clause_tracer.cli.engine import cancellable_sleep

    return OpenRouterClient(key=key, sleep=cancellable_sleep)


def build_tool_env() -> CliEnv:
    """The env of a tool that never sends: no live client is set, so a path without a guard refuses.

    The paid tools put their spend guard on this env. Without the guard, a call finds no client.
    """

    return dataclasses.replace(build_cli_env(), make_ai_client=None)


def build_cli_env() -> CliEnv:
    """Build the command-line environment from the real system.

    The Presidio package is imported here, never at the top of the module, so
    start-up loads no model. The detector loads the model at its first use.
    """

    from clause_tracer.adapters.openrouter import check_key
    from clause_tracer.adapters.presidio import IDENTITY, PresidioDetector

    _reconfigure(sys.stdout)
    _reconfigure(sys.stderr)
    _reconfigure(sys.stdin, encoding="utf-8")
    return CliEnv(
        settings_path=settings_path(),
        default_data_dir=default_data_dir(),
        clock=SystemClock(),
        password_backend=None,
        ask_passphrase=terminal_passphrase,
        stdout=sys.stdout,
        stderr=sys.stderr,
        stdout_is_terminal=sys.stdout.isatty(),
        reader=read_file_in_child,
        detector=PresidioDetector(),
        detector_name=IDENTITY,
        extra_steps=(),
        ai_client=None,
        make_ai_client=live_ai_client,
        check_key=check_key,
        ask_key=terminal_passphrase,
        ask_yes_no=terminal_yes_no,
        input_classes=production_input_classes(),
        new_cancel_flag=CancelFlag,
        catch_ctrl_c=True,
        read_line=read_line,
    )


def _reconfigure(stream: TextIO, *, encoding: str | None = None) -> None:
    if isinstance(stream, io.TextIOWrapper):
        if encoding is None:
            stream.reconfigure(errors="replace")
        else:
            stream.reconfigure(encoding=encoding, errors="replace")
