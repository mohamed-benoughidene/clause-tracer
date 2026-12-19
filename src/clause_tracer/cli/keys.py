"""Keys, the passphrase and opening the store (S6-M5-T5; Q-A4, N13 a).

One master key serves every data folder. A new store uses the key the
password store already holds and never writes over it, because a new key
would close every older folder.
"""

import getpass
import sys
import warnings
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from clause_tracer.adapters.keyring import (
    MASTER_KEY_ID,
    KeyringSecretStore,
    decode_master_key,
    encode_master_key,
    new_master_key,
    new_salt,
    unwrap_master_key,
    wrap_master_key,
)
from clause_tracer.adapters.storage import (
    DATABASE_FILE,
    KEY_SOURCE_FILE,
    Database,
    SqlCipherReviewStore,
    SqlCipherSecretStore,
    create_database,
    open_database,
    read_key_source,
)
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.words import plain_words
from clause_tracer.core import (
    KeySource,
    KeySourceRecord,
    KeyStoreState,
    SecretStore,
    SecretStoreUnavailableError,
    StepInputs,
    StorageCorruptError,
)

PassphraseSource = Callable[[str], str]
YesNoSource = Callable[[str], bool]

OPENROUTER_KEY_ID = "openrouter"


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenedStore:
    """The store and the secret store of one data folder."""

    database: Database
    store: SqlCipherReviewStore
    secrets: SecretStore
    key_source: KeySourceRecord
    master_key: bytes = field(repr=False)


def terminal_passphrase(prompt: str) -> str:
    """Ask for a passphrase in a terminal, and refuse when it is not one."""

    if not sys.stdin.isatty():
        raise CommandRefused("no_terminal", {})
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            return getpass.getpass(prompt)
    except EOFError:
        raise CommandRefused("passphrase_empty", {}) from None
    except getpass.GetPassWarning:
        raise CommandRefused("no_terminal", {}) from None


def terminal_yes_no(prompt: str) -> bool:
    """Ask one yes or no question in a terminal; only "yes" or "y" says yes."""

    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise CommandRefused("no_terminal", {})
    try:
        answer = input(prompt)
    except EOFError:
        return False
    return answer.strip().casefold() in {"y", "yes"}


def secret_store_for(
    key_source: KeySourceRecord,
    *,
    keyring_store: KeyringSecretStore,
    database: Database,
) -> SecretStore:
    """The secret store the key-source file names (open question 3)."""

    if key_source.source is KeySource.SYSTEM_KEY_STORE:
        return keyring_store
    return SqlCipherSecretStore(database)


def open_or_create_store(
    data_dir: Path,
    *,
    keyring_store: KeyringSecretStore,
    ask: PassphraseSource,
    say: Callable[[str], None],
    input_classes: Mapping[str, type[StepInputs]],
) -> OpenedStore:
    """Open the store in one folder, or make it on the first command."""

    a_new_store = (
        not (data_dir / KEY_SOURCE_FILE).exists() and not (data_dir / DATABASE_FILE).exists()
    )
    if not a_new_store:
        return _open_existing(
            data_dir,
            keyring_store=keyring_store,
            ask=ask,
            input_classes=input_classes,
        )
    key, record = _new_store_record(keyring_store=keyring_store, ask=ask, say=say)
    database = create_database(data_dir, key, record)
    return _opened(
        database,
        record,
        keyring_store=keyring_store,
        input_classes=input_classes,
        master_key=key,
    )


def _new_store_record(
    *,
    keyring_store: KeyringSecretStore,
    ask: PassphraseSource,
    say: Callable[[str], None],
) -> tuple[bytes, KeySourceRecord]:
    """The master key and the key-source record of a new store."""

    state = keyring_store.state()
    if state is KeyStoreState.READY:
        saved = keyring_store.get_secret(MASTER_KEY_ID)
        if saved is None:
            key = new_master_key()
            keyring_store.put_secret(MASTER_KEY_ID, encode_master_key(key))
        else:
            key = decode_master_key(saved)
        return key, KeySourceRecord(
            schema_version=1, source=KeySource.SYSTEM_KEY_STORE, passphrase_wrap=None
        )
    if state is KeyStoreState.LOCKED:
        raise SecretStoreUnavailableError({"provider_id": MASTER_KEY_ID, "reason": "locked"})
    say(plain_words("passphrase_intro", None, {}))
    first = ask(plain_words("passphrase_new", None, {}) + " ")
    if first == "":
        raise CommandRefused("passphrase_empty", {})
    _check_passphrase(first)
    second = ask(plain_words("passphrase_again", None, {}) + " ")
    _check_passphrase(second)
    if second != first:
        raise CommandRefused("passphrase_mismatch", {})
    key = new_master_key()
    record = KeySourceRecord(
        schema_version=1,
        source=KeySource.PASSPHRASE,
        passphrase_wrap=wrap_master_key(key, first, new_salt()),
    )
    return key, record


def _open_existing(
    data_dir: Path,
    *,
    keyring_store: KeyringSecretStore,
    ask: PassphraseSource,
    input_classes: Mapping[str, type[StepInputs]],
) -> OpenedStore:
    """Open an existing store from the source its file names."""

    record = read_key_source(data_dir)
    if record is None:
        raise StorageCorruptError({"part": "key_source"})
    if record.source is KeySource.SYSTEM_KEY_STORE:
        text = keyring_store.get_secret(MASTER_KEY_ID)
        if text is None:
            raise StorageCorruptError({"part": "master_key"})
        key = decode_master_key(text)
    else:
        wrap = record.passphrase_wrap
        if wrap is None:
            raise StorageCorruptError({"part": "key_source"})
        typed = ask(plain_words("passphrase_ask", None, {}) + " ")
        _check_passphrase(typed)
        key = unwrap_master_key(wrap, typed)
    database = open_database(data_dir, key)
    return _opened(
        database,
        record,
        keyring_store=keyring_store,
        input_classes=input_classes,
        master_key=key,
    )


def _opened(
    database: Database,
    record: KeySourceRecord,
    *,
    keyring_store: KeyringSecretStore,
    input_classes: Mapping[str, type[StepInputs]],
    master_key: bytes,
) -> OpenedStore:
    return OpenedStore(
        database=database,
        store=SqlCipherReviewStore(database, input_classes=input_classes),
        secrets=secret_store_for(record, keyring_store=keyring_store, database=database),
        key_source=record,
        master_key=master_key,
    )


def _check_passphrase(typed: str) -> None:
    """Refuse a passphrase that cannot be written as UTF-8 (owner, 5 Dec 2026)."""

    try:
        typed.encode("utf-8")
    except UnicodeEncodeError:
        raise CommandRefused("passphrase_unreadable", {}) from None
