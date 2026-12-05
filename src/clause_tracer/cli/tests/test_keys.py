"""Keys, the passphrase and opening the store (S6-M5-T5)."""

import getpass
import sys
import warnings
from pathlib import Path

import pytest
from keyring.backends.fail import Keyring as FailKeyring
from keyring.errors import KeyringLocked

from clause_tracer.adapters.keyring import (
    InMemoryPasswordBackend,
    KeyringSecretStore,
    PasswordBackend,
)
from clause_tracer.adapters.storage import (
    SqlCipherSecretStore,
    read_key_source,
)
from clause_tracer.cli.keys import (
    OpenedStore,
    open_or_create_store,
    secret_store_for,
    terminal_passphrase,
)
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.words import plain_words
from clause_tracer.core import (
    KeySource,
    SecretStoreUnavailableError,
    StorageCorruptError,
    WrongPassphraseError,
)

SAMPLE_PASSPHRASE = "sample passphrase"
MASTER_KEY_ENTRY = ("clause-tracer:master-key", "master-key")


def _no_key_store() -> PasswordBackend:
    """A password store that is not there (the keyring fail backend)."""
    return FailKeyring()  # type: ignore[no-untyped-call]


class _LockedBackend:
    """A password backend that is locked for every call."""

    def get_password(self, service: str, username: str) -> str | None:
        raise KeyringLocked("x")

    def set_password(self, service: str, username: str, password: str) -> None:
        raise KeyringLocked("x")

    def delete_password(self, service: str, username: str) -> None:
        raise KeyringLocked("x")


def _open(
    data_dir: Path,
    backend: PasswordBackend,
    *,
    answers: list[str] | None = None,
) -> tuple[OpenedStore, list[str], list[str]]:
    prompts: list[str] = []
    said: list[str] = []

    def ask(prompt: str) -> str:
        prompts.append(prompt)
        if answers is None:
            raise AssertionError("this test asks for no passphrase")
        return answers.pop(0)

    opened = open_or_create_store(
        data_dir,
        keyring_store=KeyringSecretStore(backend=backend),
        ask=ask,
        say=said.append,
        input_classes={},
    )
    return opened, prompts, said


def test_new_store_with_a_ready_key_store(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    opened, prompts, _ = _open(tmp_path, backend)
    try:
        assert backend.get_password(*MASTER_KEY_ENTRY) is not None
        record = read_key_source(tmp_path)
        assert record is not None
        assert record.source is KeySource.SYSTEM_KEY_STORE
        assert prompts == []
        assert isinstance(opened.secrets, KeyringSecretStore)
    finally:
        opened.database.close()


def test_new_store_with_a_locked_key_store_stops(tmp_path: Path) -> None:
    with pytest.raises(SecretStoreUnavailableError) as raised:
        _open(tmp_path, _LockedBackend())
    assert raised.value.context["reason"] == "locked"
    assert list(tmp_path.iterdir()) == []


def test_new_store_with_no_key_store_asks_twice(tmp_path: Path) -> None:
    opened, prompts, said = _open(
        tmp_path, _no_key_store(), answers=[SAMPLE_PASSPHRASE, SAMPLE_PASSPHRASE]
    )
    try:
        assert prompts == [
            plain_words("passphrase_new", None, {}) + " ",
            plain_words("passphrase_again", None, {}) + " ",
        ]
        assert said == [plain_words("passphrase_intro", None, {})]
        record = read_key_source(tmp_path)
        assert record is not None
        assert record.source is KeySource.PASSPHRASE
        assert isinstance(opened.secrets, SqlCipherSecretStore)
    finally:
        opened.database.close()


def test_passphrases_must_match(tmp_path: Path) -> None:
    with pytest.raises(CommandRefused) as raised:
        _open(tmp_path, _no_key_store(), answers=["one", "two"])
    assert raised.value.key == "passphrase_mismatch"
    assert list(tmp_path.iterdir()) == []


def test_passphrase_must_not_be_empty(tmp_path: Path) -> None:
    with pytest.raises(CommandRefused) as raised:
        _open(tmp_path, _no_key_store(), answers=["", ""])
    assert raised.value.key == "passphrase_empty"
    assert list(tmp_path.iterdir()) == []


def test_existing_store_opens_from_its_key_store(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    opened, _, _ = _open(tmp_path, backend)
    opened.database.close()
    again, prompts, _ = _open(tmp_path, backend)
    try:
        assert prompts == []
        record = again.key_source
        assert record.source is KeySource.SYSTEM_KEY_STORE
    finally:
        again.database.close()


def test_existing_passphrase_store_asks_once(tmp_path: Path) -> None:
    opened, _, _ = _open(tmp_path, _no_key_store(), answers=[SAMPLE_PASSPHRASE, SAMPLE_PASSPHRASE])
    opened.database.close()
    again, prompts, _ = _open(tmp_path, _no_key_store(), answers=[SAMPLE_PASSPHRASE])
    try:
        assert prompts == [plain_words("passphrase_ask", None, {}) + " "]
    finally:
        again.database.close()


def test_wrong_passphrase(tmp_path: Path) -> None:
    opened, _, _ = _open(tmp_path, _no_key_store(), answers=[SAMPLE_PASSPHRASE, SAMPLE_PASSPHRASE])
    opened.database.close()
    with pytest.raises(WrongPassphraseError):
        _open(tmp_path, _no_key_store(), answers=["not it"])


def test_never_switches_to_a_passphrase(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    opened, _, _ = _open(tmp_path, backend)
    opened.database.close()
    with pytest.raises(SecretStoreUnavailableError) as raised:
        _open(tmp_path, _no_key_store())
    assert raised.value.context["reason"] == "absent"


def test_never_switches_to_the_key_store(tmp_path: Path) -> None:
    opened, _, _ = _open(tmp_path, _no_key_store(), answers=[SAMPLE_PASSPHRASE, SAMPLE_PASSPHRASE])
    opened.database.close()
    other = InMemoryPasswordBackend()
    other.set_password(*MASTER_KEY_ENTRY, "11" * 32)
    again, prompts, _ = _open(tmp_path, other, answers=[SAMPLE_PASSPHRASE])
    try:
        assert prompts == [plain_words("passphrase_ask", None, {}) + " "]
    finally:
        again.database.close()


def test_missing_master_key_is_corrupt(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    opened, _, _ = _open(tmp_path, backend)
    opened.database.close()
    backend.delete_password(*MASTER_KEY_ENTRY)
    with pytest.raises(StorageCorruptError) as raised:
        _open(tmp_path, backend)
    assert raised.value.context == {"part": "master_key"}


def test_no_terminal_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", _NoTerminal())
    with pytest.raises(CommandRefused) as raised:
        terminal_passphrase("x")
    assert raised.value.key == "no_terminal"


def test_echo_warning_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)

    def getpass_with_warning(prompt: str) -> str:
        warnings.warn("x", getpass.GetPassWarning, stacklevel=2)
        return "typed"

    monkeypatch.setattr(getpass, "getpass", getpass_with_warning)
    with pytest.raises(CommandRefused) as raised:
        terminal_passphrase("x")
    assert raised.value.key == "no_terminal"


def test_second_store_keeps_the_first_key(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    first = tmp_path / "a"
    second = tmp_path / "b"
    first.mkdir()
    second.mkdir()
    opened_a, _, _ = _open(first, backend)
    opened_a.database.close()
    key_after_a = backend.get_password(*MASTER_KEY_ENTRY)
    opened_b, _, _ = _open(second, backend)
    opened_b.database.close()
    assert backend.get_password(*MASTER_KEY_ENTRY) == key_after_a
    again, _, _ = _open(first, backend)
    again.database.close()


def test_damaged_saved_key_is_never_replaced(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    backend.set_password(*MASTER_KEY_ENTRY, "xx")
    with pytest.raises(StorageCorruptError) as raised:
        _open(tmp_path, backend)
    assert raised.value.context == {"part": "master_key"}
    assert backend.get_password(*MASTER_KEY_ENTRY) == "xx"
    assert list(tmp_path.iterdir()) == []


def test_unreadable_new_passphrase(tmp_path: Path) -> None:
    with pytest.raises(CommandRefused) as raised:
        _open(tmp_path, _no_key_store(), answers=["ab\udcff"])
    assert raised.value.key == "passphrase_unreadable"
    assert list(tmp_path.iterdir()) == []


def test_unreadable_passphrase_for_a_store(tmp_path: Path) -> None:
    opened, _, _ = _open(tmp_path, _no_key_store(), answers=[SAMPLE_PASSPHRASE, SAMPLE_PASSPHRASE])
    opened.database.close()
    with pytest.raises(CommandRefused) as raised:
        _open(tmp_path, _no_key_store(), answers=["ab\udcff"])
    assert raised.value.key == "passphrase_unreadable"


def test_ctrl_d_at_the_passphrase(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)

    def ctrl_d(prompt: str) -> str:
        raise EOFError

    monkeypatch.setattr(getpass, "getpass", ctrl_d)
    with pytest.raises(CommandRefused) as raised:
        terminal_passphrase("x")
    assert raised.value.key == "passphrase_empty"


def test_secret_store_for_names_the_source(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    keyring_store = KeyringSecretStore(backend=backend)
    opened, _, _ = _open(tmp_path, backend)
    try:
        system = secret_store_for(
            opened.key_source, keyring_store=keyring_store, database=opened.database
        )
        assert system is keyring_store
    finally:
        opened.database.close()


class _NoTerminal:
    """A standard input that is not a terminal."""

    def isatty(self) -> bool:
        return False
