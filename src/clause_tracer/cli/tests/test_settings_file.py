"""The settings file (S6-M4-T5, open question 8)."""

import dataclasses
import json
import sys
from pathlib import Path

import pytest

from clause_tracer.cli.settings_file import (
    DEFAULT_MODEL,
    SETTINGS_FILE_NAME,
    config_dir,
    default_data_dir,
    fixed_settings,
    load_settings,
    settings_path,
)
from clause_tracer.core import ConfigError, Settings


@pytest.fixture
def folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    return tmp_path


def _write(path: Path, value: object) -> None:
    path.write_text(json.dumps(value), encoding="utf-8")


def _missing() -> Path:
    return Path("missing") / SETTINGS_FILE_NAME


def _defaults() -> Settings:
    return Settings(
        default_model=DEFAULT_MODEL,
        step_models=(),
        private_mode_default=True,
        send_why_notes=False,
        auto_delete_days=30,
        data_dir=str(default_data_dir()),
        log_level="info",
    )


def test_missing_file_gives_the_defaults(folders: Path) -> None:
    assert load_settings(folders / _missing()) == _defaults()


def test_the_default_model_is_the_one_of_adr_0010() -> None:
    assert DEFAULT_MODEL == "anthropic/claude-haiku-5.5"


def test_an_empty_model_in_the_file_is_read_as_the_default(folders: Path) -> None:
    path = folders / SETTINGS_FILE_NAME
    _write(path, {"default_model": ""})
    assert load_settings(path).default_model == DEFAULT_MODEL


def test_a_file_without_a_model_gives_the_default(folders: Path) -> None:
    path = folders / SETTINGS_FILE_NAME
    _write(path, {"log_level": "info"})
    assert load_settings(path).default_model == DEFAULT_MODEL


def test_a_set_model_is_kept(folders: Path) -> None:
    path = folders / SETTINGS_FILE_NAME
    _write(path, {"default_model": "m1"})
    assert load_settings(path).default_model == "m1"


def test_values_are_read(folders: Path) -> None:
    path = folders / SETTINGS_FILE_NAME
    _write(
        path,
        {
            "default_model": "m1",
            "step_models": {"match": "m2", "extract": "m1"},
            "private_mode_default": False,
            "send_why_notes": True,
            "auto_delete_days": 90,
            "data_dir": str(folders / "store"),
            "log_level": "debug",
        },
    )
    assert load_settings(path) == Settings(
        default_model="m1",
        step_models=(("extract", "m1"), ("match", "m2")),
        private_mode_default=False,
        send_why_notes=True,
        auto_delete_days=90,
        data_dir=str(folders / "store"),
        log_level="debug",
    )


def test_new_settings_are_read(folders: Path) -> None:
    path = folders / SETTINGS_FILE_NAME
    _write(path, {"theme": "dark", "text_size": 150, "notify_when_done": False})
    expected = dataclasses.replace(_defaults(), theme="dark", text_size=150, notify_when_done=False)
    assert load_settings(path) == expected


def test_a_file_without_the_welcome_mark_is_read(folders: Path) -> None:
    path = folders / SETTINGS_FILE_NAME
    _write(path, {"theme": "dark"})
    assert load_settings(path).welcome_done is False
    _write(path, {"welcome_done": True})
    assert load_settings(path).welcome_done is True


def test_theme_not_offered_is_refused(folders: Path) -> None:
    path = folders / SETTINGS_FILE_NAME
    _write(path, {"theme": "blue"})
    with pytest.raises(ConfigError) as raised:
        load_settings(path)
    assert raised.value.context == {"setting": "theme"}


def test_text_size_as_a_string_is_refused(folders: Path) -> None:
    path = folders / SETTINGS_FILE_NAME
    _write(path, {"text_size": "150"})
    with pytest.raises(ConfigError) as raised:
        load_settings(path)
    assert raised.value.context == {"setting": "text_size"}


def test_unknown_setting_is_refused(folders: Path) -> None:
    path = folders / SETTINGS_FILE_NAME
    _write(path, {"colour": "red"})
    with pytest.raises(ConfigError) as raised:
        load_settings(path)
    assert raised.value.context == {"setting": "colour"}


def test_wrong_type_is_refused(folders: Path) -> None:
    path = folders / SETTINGS_FILE_NAME
    _write(path, {"auto_delete_days": "30"})
    with pytest.raises(ConfigError) as raised:
        load_settings(path)
    assert raised.value.context == {"setting": "auto_delete_days"}


def test_value_not_offered_is_refused(folders: Path) -> None:
    path = folders / SETTINGS_FILE_NAME
    _write(path, {"auto_delete_days": 14})
    with pytest.raises(ConfigError) as raised:
        load_settings(path)
    assert raised.value.context == {"setting": "auto_delete_days"}


def test_relative_data_dir_is_refused(folders: Path) -> None:
    path = folders / SETTINGS_FILE_NAME
    _write(path, {"data_dir": "store"})
    with pytest.raises(ConfigError) as raised:
        load_settings(path)
    assert raised.value.context == {"setting": "data_dir"}


def test_nul_in_data_dir_is_refused(folders: Path) -> None:
    path = folders / SETTINGS_FILE_NAME
    _write(path, {"data_dir": str(folders) + "\x00"})
    with pytest.raises(ConfigError) as raised:
        load_settings(path)
    assert raised.value.context == {"setting": "data_dir"}


def test_file_that_may_not_be_read_is_unreadable(
    folders: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(self: Path) -> bytes:
        raise PermissionError

    monkeypatch.setattr(Path, "read_bytes", refuse)
    with pytest.raises(ConfigError) as raised:
        load_settings(folders / SETTINGS_FILE_NAME)
    assert raised.value.context == {"reason": "unreadable"}


def test_file_in_place_of_the_folder_gives_the_defaults(folders: Path) -> None:
    (folders / "plain").write_text("not a folder", encoding="utf-8")
    assert load_settings(folders / "plain" / SETTINGS_FILE_NAME) == _defaults()


def test_broken_file_is_unreadable(folders: Path) -> None:
    path = folders / SETTINGS_FILE_NAME
    for data in (b"{", b'{"a":1,"a":2}', b'{"auto_delete_days": NaN}', b"[]"):
        path.write_bytes(data)
        with pytest.raises(ConfigError) as raised:
            load_settings(path)
        assert raised.value.context == {"reason": "unreadable"}


def test_error_holds_no_value_from_the_file(folders: Path) -> None:
    path = folders / SETTINGS_FILE_NAME
    _write(path, {"auto_delete_days": "Kestrel7Canary"})
    with pytest.raises(ConfigError) as raised:
        load_settings(path)
    assert raised.value.context == {"setting": "auto_delete_days"}
    assert "Kestrel7Canary" not in str(raised.value)


def test_values_the_gate_refuses_are_unreadable(folders: Path) -> None:
    path = folders / SETTINGS_FILE_NAME
    for data in (
        b'{"auto_delete_days": ' + b"9" * 5000 + b"}",
        b'{"data_dir": "/x/\\ud800"}',
        b'{"\\ud800": 1}',
    ):
        path.write_bytes(data)
        with pytest.raises(ConfigError) as raised:
            load_settings(path)
        assert raised.value.context == {"reason": "unreadable"}


def test_error_with_no_place_is_unreadable(folders: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = folders / SETTINGS_FILE_NAME
    _write(path, {})
    monkeypatch.setattr(
        "clause_tracer.cli.settings_file.load_strict_json", lambda data: {"\ud800": 1}
    )
    with pytest.raises(ConfigError) as raised:
        load_settings(path)
    assert raised.value.context == {"reason": "unreadable"}


def test_folders_follow_the_system(folders: Path) -> None:
    if sys.platform == "win32":
        assert config_dir() == folders / "roaming" / "Clause Tracer"
        assert default_data_dir() == folders / "local" / "Clause Tracer"
    else:
        assert config_dir() == folders / "config" / "clause-tracer"
        assert default_data_dir() == folders / "data" / "clause-tracer"
    assert settings_path() == config_dir() / SETTINGS_FILE_NAME


def test_relative_folder_variable_is_ignored(
    folders: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if sys.platform == "win32":
        monkeypatch.setenv("APPDATA", "relative")
        assert config_dir() == Path.home() / "AppData" / "Roaming" / "Clause Tracer"
    else:
        monkeypatch.setenv("XDG_CONFIG_HOME", "relative")
        assert config_dir() == Path.home() / ".config" / "clause-tracer"


def test_getter_returns_the_same_copy(folders: Path) -> None:
    settings = _defaults()
    getter = fixed_settings(settings)
    assert getter() is settings
    assert getter() is getter()


def test_save_then_load_returns_an_equal_settings(folders: Path) -> None:
    from clause_tracer.cli.settings_file import save_settings

    path = folders / "config" / SETTINGS_FILE_NAME
    settings = dataclasses.replace(
        _defaults(),
        theme="dark",
        text_size=150,
        notify_when_done=False,
        welcome_done=True,
        step_models=(("extract", "m1"), ("match", "m2")),
    )
    save_settings(path, settings)
    assert load_settings(path) == settings


def test_save_writes_every_key_sorted(folders: Path) -> None:
    from clause_tracer.cli.settings_file import save_settings

    path = folders / SETTINGS_FILE_NAME
    save_settings(path, _defaults())
    plain = json.loads(path.read_text(encoding="utf-8"))
    assert list(plain) == sorted(plain)
    assert set(plain) == {
        "default_model",
        "step_models",
        "private_mode_default",
        "send_why_notes",
        "auto_delete_days",
        "data_dir",
        "log_level",
        "theme",
        "text_size",
        "notify_when_done",
        "welcome_done",
    }


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes")
def test_save_creates_the_folder_private(folders: Path) -> None:
    from clause_tracer.cli.settings_file import save_settings

    path = folders / "new" / SETTINGS_FILE_NAME
    save_settings(path, _defaults())
    assert path.parent.stat().st_mode & 0o777 == 0o700


def test_save_is_atomic_when_the_replace_fails(
    folders: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from clause_tracer.cli.settings_file import save_settings

    path = folders / SETTINGS_FILE_NAME
    path.write_text("old", encoding="utf-8")

    def fail(source: object, target: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("clause_tracer.cli.settings_file.os.replace", fail)
    with pytest.raises(ConfigError) as raised:
        save_settings(path, _defaults())
    assert raised.value.context == {"setting": "settings_file"}
    assert path.read_text(encoding="utf-8") == "old"


def test_save_refuses_a_relative_data_dir(folders: Path) -> None:
    from clause_tracer.cli.settings_file import save_settings

    with pytest.raises(ConfigError) as raised:
        save_settings(folders / SETTINGS_FILE_NAME, dataclasses.replace(_defaults(), data_dir="x"))
    assert raised.value.context == {"setting": "data_dir"}


def test_save_refuses_a_bad_theme_with_the_setting_name(folders: Path) -> None:
    from clause_tracer.cli.settings_file import save_settings

    settings = _defaults()
    object.__setattr__(settings, "theme", "blue")
    with pytest.raises(ConfigError) as raised:
        save_settings(folders / SETTINGS_FILE_NAME, settings)
    assert raised.value.context == {"setting": "theme"}
