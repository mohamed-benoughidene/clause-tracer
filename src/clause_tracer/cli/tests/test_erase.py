"""Tests for "Delete everything" (S12C-M7-T3). No test names a real folder or a real key."""

from pathlib import Path

import pytest

from clause_tracer.adapters.keyring import InMemoryPasswordBackend, KeyringSecretStore
from clause_tracer.cli import erase_command
from clause_tracer.cli.engine import keyring_store_of, open_engine
from clause_tracer.cli.engine_lock import EngineLock
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.erase import EraseFailed, erase_everything
from clause_tracer.cli.settings_file import default_data_dir
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.core import (
    EngineBusyError,
    KeyStoreState,
    SecretStoreUnavailableError,
    StorageCorruptError,
)

KEYS = ("openrouter", "master-key")


def _used(tmp_path: Path) -> CliEnv:
    """An environment whose app was used: a store, a log, settings and both keys."""
    env = make_env(tmp_path)
    with open_engine(env) as engine:
        engine.opened.secrets.put_secret("openrouter", "sk-test")
    data = tmp_path / "data"
    (data / "reviews.db.backup-v3").write_bytes(b"old")
    (data / "logs" / "clause-tracer.log.1").write_bytes(b"old")
    return env


def _erase(env: CliEnv, default_dir: Path | None = None) -> None:
    erase_everything(
        settings_path=env.settings_path, default_dir=default_dir, secrets=keyring_store_of(env)
    )


def _keys_left(env: CliEnv) -> list[str]:
    secrets = keyring_store_of(env)
    return [key for key in KEYS if secrets.get_secret(key) is not None]


def test_nothing_of_the_app_is_left(tmp_path: Path) -> None:
    env = _used(tmp_path)
    assert _keys_left(env) == list(KEYS)

    _erase(env)

    assert list(tmp_path.iterdir()) == []
    assert _keys_left(env) == []


def test_a_file_of_the_user_stays(tmp_path: Path) -> None:
    env = _used(tmp_path)
    own = tmp_path / "data" / "contract.pdf"
    own.write_bytes(b"mine")

    _erase(env)

    assert list((tmp_path / "data").iterdir()) == [own]


def test_the_default_folder_goes_too(tmp_path: Path) -> None:
    env = _used(tmp_path)
    older = tmp_path / "older"
    older.mkdir()
    (older / "reviews.db").write_bytes(b"old")

    _erase(env, default_dir=older)

    assert list(tmp_path.iterdir()) == []


def test_a_second_run_finishes_what_the_first_left(tmp_path: Path) -> None:
    env = _used(tmp_path)
    (tmp_path / "data" / "reviews.db").unlink()

    with pytest.raises(StorageCorruptError), open_engine(env):
        pass
    _erase(env)

    assert list(tmp_path.iterdir()) == []


def test_a_broken_settings_file_goes_too(tmp_path: Path) -> None:
    env = _used(tmp_path)
    env.settings_path.write_bytes(b"{")

    _erase(env, default_dir=tmp_path / "data")

    assert list(tmp_path.iterdir()) == []


def test_an_open_app_stops_it_before_anything_goes(tmp_path: Path) -> None:
    env = _used(tmp_path)

    with EngineLock(tmp_path / "data"), pytest.raises(EngineBusyError):
        _erase(env)

    assert (tmp_path / "data" / "reviews.db").exists()
    assert _keys_left(env) == list(KEYS)


def test_a_locked_password_store_stops_it_before_anything_goes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _used(tmp_path)
    monkeypatch.setattr(KeyringSecretStore, "state", lambda self: KeyStoreState.LOCKED)

    with pytest.raises(SecretStoreUnavailableError):
        _erase(env)

    assert (tmp_path / "data" / "reviews.db").exists()


def test_the_keys_stay_while_a_review_file_is_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _used(tmp_path)

    def refused(self: Path, missing_ok: bool = False) -> None:
        raise PermissionError

    monkeypatch.setattr(Path, "unlink", refused)

    with pytest.raises(EraseFailed) as raised:
        _erase(env)

    assert raised.value.part == "files"
    assert _keys_left(env) == list(KEYS)


def test_the_app_still_starts_when_a_backup_could_not_go(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _used(tmp_path)
    real_unlink = Path.unlink

    def refused(self: Path, missing_ok: bool = False) -> None:
        if ".backup-" in self.name:
            raise PermissionError
        real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", refused)
    with pytest.raises(EraseFailed):
        _erase(env)
    monkeypatch.undo()

    with open_engine(env) as engine:
        assert engine.store.list_reviews() == ()
    _erase(env)
    assert list(tmp_path.iterdir()) == []


def test_a_key_that_stays_is_told(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = _used(tmp_path)
    monkeypatch.setattr(KeyringSecretStore, "delete_secret", lambda self, key: None)

    with pytest.raises(EraseFailed) as raised:
        _erase(env)

    assert raised.value.part == "keys"
    assert not (tmp_path / "data" / "reviews.db").exists()


def test_the_real_default_folder_must_be_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    env = make_env(tmp_path, settings={"data_dir": str(default_data_dir())})
    with open_engine(env):
        pass

    with pytest.raises(RuntimeError):
        _erase(env)

    assert (default_data_dir() / "reviews.db").exists()


def _fake_install(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> CliEnv:
    env = _used(tmp_path)
    assert isinstance(env.password_backend, InMemoryPasswordBackend)
    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr(erase_command, "settings_path", lambda: env.settings_path)
    monkeypatch.setattr(erase_command, "default_data_dir", lambda: tmp_path / "older")
    monkeypatch.setattr(erase_command, "KeyringSecretStore", lambda: keyring_store_of(env))
    return env


def test_the_command_deletes_everything(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = _fake_install(tmp_path, monkeypatch)

    assert erase_command.main(["delete-everything", "--yes"]) == 0

    assert list(tmp_path.iterdir()) == []
    assert _keys_left(env) == []


def test_the_command_says_when_it_did_not_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_install(tmp_path, monkeypatch)

    with EngineLock(tmp_path / "data"):
        assert erase_command.main(["delete-everything", "--yes"]) == 1

    assert (tmp_path / "data" / "reviews.db").exists()


@pytest.mark.parametrize("installed", [True, False])
def test_the_command_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, installed: bool
) -> None:
    _fake_install(tmp_path, monkeypatch)
    monkeypatch.setattr("sys.frozen", installed, raising=False)
    words = ["delete-everything"] if installed else ["delete-everything", "--yes"]

    assert erase_command.main(words) == 2

    assert (tmp_path / "data" / "reviews.db").exists()
