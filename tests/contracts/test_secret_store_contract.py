"""The SecretStore behaviour suite (S1-M4-T4, T2, ADR 0006).

Run against the fake, the keyring adapter with an in-memory backend, and
the real password store (marked `real_keyring`).
"""

import os
import sys
import uuid
from collections.abc import Iterator

import keyring
import pytest

from clause_tracer.adapters.keyring import InMemoryPasswordBackend, KeyringSecretStore
from clause_tracer.core import InMemorySecretStore, SecretStore, SecretStoreUnavailableError

PROVIDER_ID = "openrouter"


def _assert_pinned(backend: object) -> None:
    if sys.platform == "linux":
        from keyring.backends.SecretService import Keyring as SecretKeyring

        assert type(backend) is SecretKeyring
    elif sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring

        assert type(backend) is WinVaultKeyring
    else:
        assert type(backend) is keyring.backends.fail.Keyring


@pytest.fixture(
    params=[
        "in_memory",
        "keyring_memory",
        pytest.param("keyring_real", marks=pytest.mark.real_keyring),
    ]
)
def secret_store(request: pytest.FixtureRequest) -> Iterator[SecretStore]:
    if request.param == "in_memory":
        yield InMemorySecretStore()
        return
    if request.param == "keyring_memory":
        yield KeyringSecretStore(backend=InMemoryPasswordBackend())
        return
    if request.param == "keyring_real":
        if os.environ.get("CLAUSE_TRACER_REAL_KEYRING") != "1":
            pytest.fail("set CLAUSE_TRACER_REAL_KEYRING=1 to use the real password store")
        store = KeyringSecretStore(service_prefix=f"clause-tracer-test-{uuid.uuid4().hex}")
        _assert_pinned(store.backend)
        yield store
        store.delete_secret(PROVIDER_ID)
        return
    raise AssertionError(f"unknown secret store param {request.param}")


@pytest.fixture(params=["in_memory", "keyring_fail"])
def unavailable_secret_store(request: pytest.FixtureRequest) -> SecretStore:
    if request.param == "in_memory":
        return InMemorySecretStore(available=False)
    if request.param == "keyring_fail":
        return KeyringSecretStore(backend=keyring.backends.fail.Keyring())
    raise AssertionError(f"unknown secret store param {request.param}")


def test_put_then_get(secret_store: SecretStore) -> None:
    secret_store.put_secret(PROVIDER_ID, "sk-test")
    assert secret_store.get_secret(PROVIDER_ID) == "sk-test"


def test_get_missing_is_none(secret_store: SecretStore) -> None:
    assert secret_store.get_secret(PROVIDER_ID) is None


def test_put_twice_keeps_the_last(secret_store: SecretStore) -> None:
    secret_store.put_secret(PROVIDER_ID, "first")
    secret_store.put_secret(PROVIDER_ID, "second")
    assert secret_store.get_secret(PROVIDER_ID) == "second"


def test_delete_missing_succeeds(secret_store: SecretStore) -> None:
    # I8: deleting a missing id does nothing.
    secret_store.delete_secret(PROVIDER_ID)


def test_delete_then_get_is_none(secret_store: SecretStore) -> None:
    secret_store.put_secret(PROVIDER_ID, "sk-test")
    secret_store.delete_secret(PROVIDER_ID)
    assert secret_store.get_secret(PROVIDER_ID) is None


def test_unavailable_store_raises(unavailable_secret_store: SecretStore) -> None:
    with pytest.raises(SecretStoreUnavailableError) as raised:
        unavailable_secret_store.get_secret(PROVIDER_ID)
    assert raised.value.context["provider_id"] == PROVIDER_ID
    with pytest.raises(SecretStoreUnavailableError):
        unavailable_secret_store.put_secret(PROVIDER_ID, "sk-test")
    with pytest.raises(SecretStoreUnavailableError):
        unavailable_secret_store.delete_secret(PROVIDER_ID)
