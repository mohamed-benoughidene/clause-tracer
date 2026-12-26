"""The keyring SecretStore adapter (S6-M2-T4)."""

import importlib.util
import sys
from collections.abc import Callable
from typing import cast

import keyring
import pytest
from keyring.backends.fail import Keyring as FailKeyring
from keyring.errors import KeyringLocked, PasswordDeleteError

from clause_tracer.adapters.keyring import KeyringSecretStore, pinned_backend
from clause_tracer.adapters.keyring.memory_backend import InMemoryPasswordBackend
from clause_tracer.adapters.keyring.store import (
    DEFAULT_SERVICE_PREFIX,
    SEPARATE_SERVICE_PREFIX,
    STATE_PROBE_ID,
)
from clause_tracer.core import KeyStoreState, SecretStoreUnavailableError

PROVIDER_ID = "openrouter"


class _RaisingBackend:
    def __init__(self, error: Exception) -> None:
        self.error = error

    def get_password(self, service: str, username: str) -> str | None:
        raise self.error

    def set_password(self, service: str, username: str, password: str) -> None:
        raise self.error

    def delete_password(self, service: str, username: str) -> None:
        raise self.error


class _Recorder:
    def __init__(self, delete_error: Exception | None = None) -> None:
        self.calls: list[tuple[str, str, str]] = []
        self.delete_error = delete_error

    def get_password(self, service: str, username: str) -> str | None:
        return None

    def set_password(self, service: str, username: str, password: str) -> None:
        self.calls.append(("set", service, username))

    def delete_password(self, service: str, username: str) -> None:
        self.calls.append(("delete", service, username))
        if self.delete_error is not None:
            raise self.delete_error


def test_saves_under_prefix_and_provider() -> None:
    backend = InMemoryPasswordBackend()
    store = KeyringSecretStore(backend=backend)
    store.put_secret(PROVIDER_ID, "sk-test")
    assert backend.get_password(f"{DEFAULT_SERVICE_PREFIX}:{PROVIDER_ID}", PROVIDER_ID) == "sk-test"


def test_delete_missing_does_nothing() -> None:
    store = KeyringSecretStore(backend=InMemoryPasswordBackend())
    store.delete_secret(PROVIDER_ID)


def test_put_deletes_before_it_sets() -> None:
    recorder = _Recorder()
    KeyringSecretStore(backend=recorder).put_secret(PROVIDER_ID, "second")
    expected = (
        "delete",
        f"{DEFAULT_SERVICE_PREFIX}:{PROVIDER_ID}",
        PROVIDER_ID,
    )
    assert recorder.calls == [
        expected,
        ("set", f"{DEFAULT_SERVICE_PREFIX}:{PROVIDER_ID}", PROVIDER_ID),
    ]


def test_put_ignores_a_missing_old_secret() -> None:
    recorder = _Recorder(PasswordDeleteError("No such password!"))
    KeyringSecretStore(backend=recorder).put_secret(PROVIDER_ID, "second")
    assert recorder.calls[-1][0] == "set"


def test_size_limit() -> None:
    store = KeyringSecretStore(backend=InMemoryPasswordBackend())
    store.put_secret(PROVIDER_ID, "a" * 1280)
    with pytest.raises(ValueError, match="2,560 bytes"):
        store.put_secret(PROVIDER_ID, "a" * 1281)
    store.put_secret(PROVIDER_ID, "\U0001f600" * 640)
    with pytest.raises(ValueError, match="2,560 bytes"):
        store.put_secret(PROVIDER_ID, "\U0001f600" * 641)


def test_locked_is_unavailable_and_says_locked() -> None:
    store = KeyringSecretStore(backend=_RaisingBackend(KeyringLocked("x")))
    calls: tuple[Callable[[], object], ...] = (
        lambda: store.get_secret(PROVIDER_ID),
        lambda: store.put_secret(PROVIDER_ID, "sk-test"),
        lambda: store.delete_secret(PROVIDER_ID),
    )
    for call in calls:
        with pytest.raises(SecretStoreUnavailableError) as raised:
            call()
        assert raised.value.context == {"provider_id": PROVIDER_ID, "reason": "locked"}


def test_no_keyring_is_absent() -> None:
    store = KeyringSecretStore(backend=FailKeyring())  # type: ignore[no-untyped-call]
    with pytest.raises(SecretStoreUnavailableError) as raised:
        store.get_secret(PROVIDER_ID)
    assert raised.value.context == {"provider_id": PROVIDER_ID, "reason": "absent"}


def test_os_error_is_failed() -> None:
    store = KeyringSecretStore(backend=_RaisingBackend(OSError("x")))
    with pytest.raises(SecretStoreUnavailableError) as raised:
        store.get_secret(PROVIDER_ID)
    assert raised.value.context == {"provider_id": PROVIDER_ID, "reason": "failed"}


def test_other_errors_are_not_caught() -> None:
    store = KeyringSecretStore(backend=_RaisingBackend(ValueError("x")))
    with pytest.raises(ValueError, match="x"):
        store.get_secret(PROVIDER_ID)


def test_state() -> None:
    assert KeyringSecretStore(backend=InMemoryPasswordBackend()).state() is KeyStoreState.READY
    assert (
        KeyringSecretStore(backend=_RaisingBackend(KeyringLocked("x"))).state()
        is KeyStoreState.LOCKED
    )
    assert (
        KeyringSecretStore(backend=FailKeyring()).state()  # type: ignore[no-untyped-call]
        is KeyStoreState.ABSENT
    )
    with pytest.raises(SecretStoreUnavailableError) as raised:
        KeyringSecretStore(backend=_RaisingBackend(OSError("x"))).state()
    assert raised.value.context == {
        "provider_id": STATE_PROBE_ID,
        "reason": "failed",
    }


def test_secret_service_not_available_is_absent() -> None:
    if sys.platform == "linux":
        from secretstorage.exceptions import SecretServiceNotAvailableException

        store = KeyringSecretStore(backend=_RaisingBackend(SecretServiceNotAvailableException("x")))
        with pytest.raises(SecretStoreUnavailableError) as raised:
            store.get_secret(PROVIDER_ID)
        assert raised.value.context == {
            "provider_id": PROVIDER_ID,
            "reason": "absent",
        }
    else:
        assert sys.platform == "win32"


def _state_when_the_service_raises(monkeypatch: pytest.MonkeyPatch, error: Exception) -> object:
    """Ask the real Linux backend for its state, with SecretStorage patched."""
    if sys.platform == "linux":
        import secretstorage

        def refused(connection: object, session: object = None) -> None:
            raise error

        monkeypatch.setattr(secretstorage, "dbus_init", object)
        monkeypatch.setattr(secretstorage, "get_default_collection", refused)
        try:
            return KeyringSecretStore().state()
        except SecretStoreUnavailableError as raised:
            return raised.context["reason"]
    raise AssertionError("the Secret Service is on Linux only")


def _unavailable_after(reply_name: str) -> Exception:
    """Build the error SecretStorage raises from a D-Bus error reply (Linux)."""
    if sys.platform == "linux":
        from jeepney.wrappers import DBusErrorResponse
        from secretstorage.exceptions import SecretServiceNotAvailableException

        reply = DBusErrorResponse.__new__(DBusErrorResponse)
        reply.name = reply_name
        reply.data = ()
        error = SecretServiceNotAvailableException("x")
        error.__cause__ = reply
        return error
    raise AssertionError("the Secret Service is on Linux only")


def test_no_secret_service_on_the_bus_is_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    if sys.platform == "linux":
        error = _unavailable_after("org.freedesktop.DBus.Error.ServiceUnknown")
        assert _state_when_the_service_raises(monkeypatch, error) is KeyStoreState.ABSENT
    else:
        assert sys.platform == "win32"


@pytest.mark.parametrize(
    "reply_name",
    ["org.freedesktop.DBus.Error.NoReply", "org.freedesktop.DBus.Error.Spawn.ExecFailed"],
)
def test_a_service_that_fails_is_not_absent(
    monkeypatch: pytest.MonkeyPatch, reply_name: str
) -> None:
    if sys.platform == "linux":
        error = _unavailable_after(reply_name)
        assert _state_when_the_service_raises(monkeypatch, error) == "failed"
    else:
        assert sys.platform == "win32"


def test_closed_create_window_is_locked(monkeypatch: pytest.MonkeyPatch) -> None:
    if sys.platform == "linux":
        from secretstorage.exceptions import PromptDismissedException

        error = PromptDismissedException("Prompt dismissed.")
        assert _state_when_the_service_raises(monkeypatch, error) is KeyStoreState.LOCKED
    else:
        assert sys.platform == "win32"


def test_other_dbus_error_is_failed() -> None:
    if sys.platform == "linux":
        from jeepney.wrappers import DBusErrorResponse

        reply = DBusErrorResponse.__new__(DBusErrorResponse)
        reply.name = "org.freedesktop.DBus.Error.AccessDenied"
        reply.data = ()
        store = KeyringSecretStore(backend=_RaisingBackend(reply))
        with pytest.raises(SecretStoreUnavailableError) as raised:
            store.get_secret(PROVIDER_ID)
        assert raised.value.context == {"provider_id": PROVIDER_ID, "reason": "failed"}
    else:
        assert sys.platform == "win32"


def test_pinned_backend_class() -> None:
    backend = pinned_backend()
    if sys.platform == "linux":
        from keyring.backends.SecretService import Keyring as SecretKeyring

        assert type(backend) is SecretKeyring
    elif sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring

        assert type(backend) is WinVaultKeyring
    else:
        assert type(backend) is FailKeyring
    assert importlib.util.find_spec("keyrings") is None


def test_pinned_backend_ignores_keyring_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "KEYRING_PROPERTY_PREFERRED_COLLECTION",
        "/org/freedesktop/secrets/collection/other",
    )
    monkeypatch.setenv("KEYRING_PROPERTY_SCHEME", "KeePassXC")
    monkeypatch.setenv("KEYRING_PROPERTY_PERSIST", "enterprise")
    backend = pinned_backend()
    if sys.platform == "linux":
        from keyring.backends.SecretService import Keyring as SecretKeyring

        assert vars(cast("object", backend)) == {}
        assert cast(SecretKeyring, backend).scheme == "default"
    elif sys.platform == "win32":
        assert vars(cast("object", backend)) == {"_persist": 2}


def test_windows_saves_for_this_computer_only() -> None:
    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring

        assert cast(WinVaultKeyring, pinned_backend()).persist == 2
    else:
        assert sys.platform != "win32"


def test_never_asks_keyring_to_find_a_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    def refused() -> None:
        raise AssertionError("keyring.get_keyring was called")

    monkeypatch.setattr(keyring, "get_keyring", refused)
    monkeypatch.setattr(keyring.core, "get_keyring", refused)
    KeyringSecretStore()
    store = KeyringSecretStore(backend=InMemoryPasswordBackend())
    store.put_secret(PROVIDER_ID, "sk-test")
    assert store.get_secret(PROVIDER_ID) == "sk-test"


def test_a_test_can_never_change_the_real_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    recorder = InMemoryPasswordBackend()
    recorder.set_password("clause-tracer:openrouter", PROVIDER_ID, "the real key")
    monkeypatch.setattr("clause_tracer.adapters.keyring.store.pinned_backend", lambda: recorder)
    real = KeyringSecretStore()

    with pytest.raises(RuntimeError, match="real password store"):
        real.delete_secret(PROVIDER_ID)
    with pytest.raises(RuntimeError, match="real password store"):
        real.put_secret(PROVIDER_ID, "sk-test")

    assert real.get_secret(PROVIDER_ID) == "the real key"


def test_a_separate_store_has_its_own_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    recorder = InMemoryPasswordBackend()
    recorder.set_password("clause-tracer:openrouter", PROVIDER_ID, "the real key")
    monkeypatch.setattr("clause_tracer.adapters.keyring.store.pinned_backend", lambda: recorder)
    separate = KeyringSecretStore(service_prefix=SEPARATE_SERVICE_PREFIX)

    separate.put_secret(PROVIDER_ID, "sk-test")
    separate.delete_secret(PROVIDER_ID)

    assert separate.get_secret(PROVIDER_ID) is None
    assert recorder.get_password("clause-tracer:openrouter", PROVIDER_ID) == "the real key"
