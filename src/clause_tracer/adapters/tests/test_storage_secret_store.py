"""The SecretStore inside the encrypted file (S6-M3-T7, N13 b)."""

from pathlib import Path

import pytest

from clause_tracer.adapters.storage import (
    SqlCipherSecretStore,
    create_database,
    open_database,
)
from clause_tracer.core import (
    KeySource,
    KeySourceRecord,
    SecretStoreUnavailableError,
)

SAMPLE_KEY = bytes(range(32))
KEY_SOURCE = KeySourceRecord(
    schema_version=1, source=KeySource.SYSTEM_KEY_STORE, passphrase_wrap=None
)
PROVIDER_ID = "openrouter"
CANARY = "Kestrel7Canary"


def test_secret_survives_close_and_open(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    SqlCipherSecretStore(database).put_secret(PROVIDER_ID, "sk-test")
    database.close()
    reopened = open_database(tmp_path, SAMPLE_KEY)
    try:
        assert SqlCipherSecretStore(reopened).get_secret(PROVIDER_ID) == "sk-test"
    finally:
        reopened.close()


def test_secret_is_not_in_the_file(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    SqlCipherSecretStore(database).put_secret(PROVIDER_ID, CANARY)
    database.close()
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert CANARY.encode() not in path.read_bytes()


def test_unavailable_reason_is_failed(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    database.close()
    store = SqlCipherSecretStore(database)
    with pytest.raises(SecretStoreUnavailableError) as raised:
        store.get_secret(PROVIDER_ID)
    assert dict(raised.value.context) == {"provider_id": "openrouter", "reason": "failed"}


def test_surrogate_secret_is_refused(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        store = SqlCipherSecretStore(database)
        with pytest.raises(ValueError, match="the secret is not valid text"):
            store.put_secret(PROVIDER_ID, "sk-\udcff")
        assert store.get_secret(PROVIDER_ID) is None
    finally:
        database.close()
