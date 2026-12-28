"""The settings file (S6-M4-T5, open question 8).

The file is read once at start-up and the copy is passed in (I13, Q-D3).
A broken file gives ConfigError with the setting or the reason, and never
holds a value from the file (I9).
"""

import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from clause_tracer.cli.strict_json import StrictJsonError, load_strict_json
from clause_tracer.core import ConfigError, Settings

SETTINGS_FILE_NAME = "settings.json"
MAX_SETTINGS_BYTES = 1_048_576
# The model of a new installation (ADR 0010, amended 26 Dec 2026).
# An empty model in the file or in a setting is read as this one.
DEFAULT_MODEL = "anthropic/claude-haiku-5.5"

SettingsGetter = Callable[[], Settings]


def _absolute_env(name: str) -> Path | None:
    value = os.environ.get(name)
    if value is None:
        return None
    path = Path(value)
    if not path.is_absolute():
        return None
    return path


def config_dir() -> Path:
    """The folder that holds the settings file."""

    if sys.platform == "win32":
        base = _absolute_env("APPDATA") or Path.home() / "AppData" / "Roaming"
        return base / "Clause Tracer"
    base = _absolute_env("XDG_CONFIG_HOME") or Path.home() / ".config"
    return base / "clause-tracer"


def default_data_dir() -> Path:
    """The data folder when the settings file does not name one."""

    if sys.platform == "win32":
        base = _absolute_env("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
        return base / "Clause Tracer"
    base = _absolute_env("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return base / "clause-tracer"


def settings_path() -> Path:
    """The full path of the settings file."""

    return config_dir() / SETTINGS_FILE_NAME


class _SettingsFile(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    default_model: str = DEFAULT_MODEL
    step_models: dict[str, str] = {}
    private_mode_default: bool = True
    send_why_notes: bool = False
    auto_delete_days: Literal[7, 30, 90] = 30
    data_dir: str | None = None
    log_level: Literal["error", "warning", "info", "debug"] = "info"
    theme: Literal["system", "light", "dark"] = "system"
    text_size: Literal[100, 125, 150, 200] = 100
    notify_when_done: bool = True
    welcome_done: bool = False


def load_settings(path: Path) -> Settings:
    """Read the settings file, or the Spec 14.3 defaults when it is missing."""

    return _settings_from_file(_read_file(path))


def _settings_from_file(file: _SettingsFile) -> Settings:
    is_bad_data_dir = file.data_dir is not None and (
        "\x00" in file.data_dir or not Path(file.data_dir).is_absolute()
    )
    if is_bad_data_dir:
        raise ConfigError({"setting": "data_dir"})
    return Settings(
        default_model=file.default_model or DEFAULT_MODEL,
        step_models=tuple(sorted(file.step_models.items())),
        private_mode_default=file.private_mode_default,
        send_why_notes=file.send_why_notes,
        auto_delete_days=file.auto_delete_days,
        data_dir=file.data_dir or str(default_data_dir()),
        log_level=file.log_level,
        theme=file.theme,
        text_size=file.text_size,
        notify_when_done=file.notify_when_done,
        welcome_done=file.welcome_done,
    )


def _file_from_settings(settings: Settings) -> dict[str, object]:
    return {
        "default_model": settings.default_model,
        "step_models": dict(settings.step_models),
        "private_mode_default": settings.private_mode_default,
        "send_why_notes": settings.send_why_notes,
        "auto_delete_days": settings.auto_delete_days,
        "data_dir": settings.data_dir,
        "log_level": settings.log_level,
        "theme": settings.theme,
        "text_size": settings.text_size,
        "notify_when_done": settings.notify_when_done,
        "welcome_done": settings.welcome_done,
    }


def save_settings(path: Path, settings: Settings) -> None:
    """Write the settings file, with the same checks as the reader."""

    try:
        file = _SettingsFile.model_validate(_file_from_settings(settings))
    except ValidationError as error:
        raise ConfigError({"setting": str(error.errors()[0]["loc"][0])}) from None
    is_bad_data_dir = file.data_dir is not None and (
        "\x00" in file.data_dir or not Path(file.data_dir).is_absolute()
    )
    if is_bad_data_dir:
        raise ConfigError({"setting": "data_dir"})
    text = json.dumps(file.model_dump(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    temporary = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, path)
    except OSError:
        raise ConfigError({"setting": "settings_file"}) from None


def _read_file(path: Path) -> _SettingsFile:
    try:
        data = path.read_bytes()
    except (FileNotFoundError, NotADirectoryError):
        return _SettingsFile()
    except OSError:
        raise ConfigError({"reason": "unreadable"}) from None
    if len(data) > MAX_SETTINGS_BYTES:
        raise ConfigError({"reason": "unreadable"})
    try:
        plain = load_strict_json(data)
    except StrictJsonError:
        raise ConfigError({"reason": "unreadable"}) from None
    if not isinstance(plain, dict):
        raise ConfigError({"reason": "unreadable"})
    try:
        return _SettingsFile.model_validate(plain)
    except ValidationError as error:
        has_no_place = not error.errors()[0]["loc"]
        if has_no_place:
            raise ConfigError({"reason": "unreadable"}) from None
        raise ConfigError({"setting": str(error.errors()[0]["loc"][0])}) from None


def fixed_settings(settings: Settings) -> SettingsGetter:
    """A getter that returns the copy read at start-up (ADR 0005)."""

    return lambda: settings
