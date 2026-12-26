"""Tests against this computer's real password store (S6-M2-T5)."""

import os
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from clause_tracer.adapters.keyring import (
    MASTER_KEY_ID,
    KeyringSecretStore,
    decode_master_key,
    encode_master_key,
)
from clause_tracer.cli.erase import erase_everything
from clause_tracer.core import KeyStoreState

pytestmark = pytest.mark.real_keyring

PROVIDER_ID = "openrouter"
SAMPLE_KEY = bytes(range(32))


@pytest.fixture
def real_store() -> Iterator[tuple[KeyringSecretStore, str]]:
    if os.environ.get("CLAUSE_TRACER_REAL_KEYRING") != "1":
        pytest.fail("set CLAUSE_TRACER_REAL_KEYRING=1 to use the real password store")
    prefix = f"clause-tracer-test-{uuid.uuid4().hex}"
    store = KeyringSecretStore(service_prefix=prefix)
    yield store, prefix
    store.delete_secret(PROVIDER_ID)
    store.delete_secret(MASTER_KEY_ID)


def test_real_backend_is_pinned(
    real_store: tuple[KeyringSecretStore, str],
) -> None:
    store, _prefix = real_store
    if sys.platform == "linux":
        from keyring.backends.SecretService import Keyring as SecretKeyring

        assert type(store.backend) is SecretKeyring
    elif sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring

        assert type(store.backend) is WinVaultKeyring
    else:
        from keyring.backends.fail import Keyring as FailKeyring

        assert type(store.backend) is FailKeyring


def test_real_store_state_is_ready(
    real_store: tuple[KeyringSecretStore, str],
) -> None:
    store, _prefix = real_store
    assert store.state() is KeyStoreState.READY


def test_real_store_holds_the_largest_secret(
    real_store: tuple[KeyringSecretStore, str],
) -> None:
    store, _prefix = real_store
    secret = "a" * 1280
    store.put_secret(PROVIDER_ID, secret)
    assert store.get_secret(PROVIDER_ID) == secret


def test_real_master_key_round_trips(
    real_store: tuple[KeyringSecretStore, str],
) -> None:
    store, _prefix = real_store
    store.put_secret(MASTER_KEY_ID, encode_master_key(SAMPLE_KEY))
    assert decode_master_key(store.get_secret(MASTER_KEY_ID) or "") == SAMPLE_KEY


def test_real_put_leaves_no_old_copy(
    real_store: tuple[KeyringSecretStore, str],
) -> None:
    store, prefix = real_store
    if sys.platform == "win32":
        from win32ctypes.pywin32 import win32cred
        from win32ctypes.pywin32.pywintypes import error as Win32Error

        store.put_secret(PROVIDER_ID, "first")
        store.put_secret(PROVIDER_ID, "second")
        with pytest.raises(Win32Error) as raised:
            win32cred.CredRead(
                Type=win32cred.CRED_TYPE_GENERIC,
                TargetName=f"{PROVIDER_ID}@{prefix}:{PROVIDER_ID}",
            )
        assert raised.value.winerror == 1168
    else:
        assert sys.platform == "linux"


def test_real_windows_credential_stays_on_this_computer(
    real_store: tuple[KeyringSecretStore, str],
) -> None:
    store, prefix = real_store
    if sys.platform == "win32":
        from win32ctypes.pywin32 import win32cred

        store.put_secret(PROVIDER_ID, "sk-test")
        credential = win32cred.CredRead(
            Type=win32cred.CRED_TYPE_GENERIC,
            TargetName=f"{prefix}:{PROVIDER_ID}",
        )
        assert credential["Persist"] == win32cred.CRED_PERSIST_LOCAL_MACHINE
    else:
        assert sys.platform == "linux"


def test_delete_everything_removes_both_keys(
    real_store: tuple[KeyringSecretStore, str], tmp_path: Path
) -> None:
    store, _prefix = real_store
    store.put_secret(PROVIDER_ID, "sk-test")
    store.put_secret(MASTER_KEY_ID, encode_master_key(SAMPLE_KEY))
    data = tmp_path / "data"
    data.mkdir()
    (data / "reviews.db").write_bytes(b"reviews")

    erase_everything(
        settings_path=tmp_path / "config" / "settings.json", default_dir=data, secrets=store
    )

    assert not data.exists()
    assert store.get_secret(PROVIDER_ID) is None
    assert store.get_secret(MASTER_KEY_ID) is None
