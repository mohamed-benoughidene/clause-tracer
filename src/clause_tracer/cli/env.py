"""What the commands need from outside (S6-M5-T7).

`env.py` imports nothing from `_wiring`, `commands` or `engine`, so the
composition root can build it with no import loop.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, TextIO

from clause_tracer.adapters.keyring import DEFAULT_SERVICE_PREFIX, PasswordBackend
from clause_tracer.cli.events import Event
from clause_tracer.cli.keys import (
    PassphraseSource,
    YesNoSource,
    terminal_passphrase,
    terminal_yes_no,
)
from clause_tracer.cli.pipeline import Reader
from clause_tracer.cli.steps import StepSpec
from clause_tracer.core import AiClient, Clock, PiiDetector, StepInputs


class CancelSwitch(Protocol):
    """One run's cancel switch: a caller can set it and the run can read it."""

    def set(self) -> None: ...

    def __call__(self) -> bool: ...


def no_read_line(prompt: str) -> str | None:
    """Read no line: the default of an environment that asks nothing."""

    return None


@dataclass(frozen=True, slots=True, kw_only=True)
class CliEnv:
    """The things the commands need from outside."""

    settings_path: Path
    clock: Clock
    password_backend: PasswordBackend | None
    ask_passphrase: PassphraseSource
    stdout: TextIO
    stderr: TextIO
    stdout_is_terminal: bool
    reader: Reader
    detector: PiiDetector
    extra_steps: tuple[StepSpec, ...]
    ai_client: AiClient | None
    input_classes: Mapping[str, type[StepInputs]]
    new_cancel_flag: Callable[[], CancelSwitch]
    catch_ctrl_c: bool
    detector_name: str = "none"
    read_line: Callable[[str], str | None] = no_read_line
    ask_key: PassphraseSource = terminal_passphrase
    ask_yes_no: YesNoSource = terminal_yes_no
    check_key: Callable[[str], bool] | None = None
    make_ai_client: Callable[[Callable[[], str]], AiClient] | None = None
    event_sink: Callable[[Event], None] | None = None
    # The name before every entry in the password store. A separate data folder has its own.
    password_prefix: str = DEFAULT_SERVICE_PREFIX
    # The real default data folder. None: this environment does not know it, and never deletes it.
    default_data_dir: Path | None = None
