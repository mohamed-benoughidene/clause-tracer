"""Fit the system password store to the SecretStore port (S6-M2-T4)."""

import os
import sys
from typing import NoReturn, Protocol

from keyring.errors import (
    InitError,
    KeyringError,
    KeyringLocked,
    NoKeyringError,
    PasswordDeleteError,
)

from clause_tracer.core import KeyStoreState, SecretStoreUnavailableError

WINDOWS_CREDENTIAL_LIMIT_BYTES = 2560
DEFAULT_SERVICE_PREFIX = "clause-tracer"
SEPARATE_SERVICE_PREFIX = "clause-tracer-separate"
STATE_PROBE_ID = "state-probe"
_SERVICE_UNKNOWN = "org.freedesktop.DBus.Error.ServiceUnknown"


class PasswordBackend(Protocol):
    """What the store needs from a password backend."""

    def get_password(self, service: str, username: str) -> str | None: ...

    def set_password(self, service: str, username: str, password: str) -> None: ...

    def delete_password(self, service: str, username: str) -> None: ...


def pinned_backend() -> PasswordBackend:
    """Build the backend class for this system, never through keyring."""
    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring

        windows_backend = WinVaultKeyring()  # type: ignore[no-untyped-call]
        vars(windows_backend).clear()
        windows_backend.persist = "local machine"
        return windows_backend
    if sys.platform == "linux":
        from keyring.backends.SecretService import Keyring

        linux_backend = Keyring()  # type: ignore[no-untyped-call]
        vars(linux_backend).clear()
        return linux_backend
    from keyring.backends.fail import Keyring as FailKeyring

    fail_backend = FailKeyring()
    vars(fail_backend).clear()
    return fail_backend


def _classify_secret_service(error: Exception) -> str | None:
    """Return the reason for a Secret Service error, or None for any other (Linux)."""
    if sys.platform == "linux":
        from jeepney.wrappers import DBusErrorResponse
        from secretstorage.exceptions import (
            PromptDismissedException,
            SecretServiceNotAvailableException,
            SecretStorageException,
        )

        cause = error.__cause__ if isinstance(error, InitError) else error
        if isinstance(cause, PromptDismissedException):
            return "locked"
        if isinstance(cause, SecretServiceNotAvailableException):
            reply = cause.__cause__
            service_failed = isinstance(reply, DBusErrorResponse) and reply.name != _SERVICE_UNKNOWN
            return "failed" if service_failed else "absent"
        if isinstance(cause, (SecretStorageException, DBusErrorResponse)):
            return "failed"
    return None


def _classify(error: Exception) -> str | None:
    """Return locked, absent, failed, or None when it is not a backend error."""
    if isinstance(error, KeyringLocked):
        return "locked"
    if isinstance(error, NoKeyringError):
        return "absent"
    secret_service_reason = _classify_secret_service(error)
    if secret_service_reason is not None:
        return secret_service_reason
    if isinstance(error, (KeyringError, OSError, RuntimeError)):
        return "failed"
    if sys.platform == "win32":
        from win32ctypes.pywin32.pywintypes import error as Win32Error

        if isinstance(error, Win32Error):
            return "failed"
    return None


class KeyringSecretStore:
    """The SecretStore port over the system password store (ADR 0006)."""

    def __init__(
        self,
        *,
        service_prefix: str = DEFAULT_SERVICE_PREFIX,
        backend: PasswordBackend | None = None,
    ) -> None:
        self._service_prefix = service_prefix
        self._backend = pinned_backend() if backend is None else backend
        self._holds_the_real_entries = backend is None and service_prefix == DEFAULT_SERVICE_PREFIX

    @property
    def backend(self) -> PasswordBackend:
        """Return the backend in use."""
        return self._backend

    def get_secret(self, provider_id: str) -> str | None:
        """Read one secret, or None when nothing is stored."""
        try:
            return self._backend.get_password(self._service(provider_id), provider_id)
        except Exception as error:
            self._raise(provider_id, error)

    def put_secret(self, provider_id: str, secret: str) -> None:
        """Store one secret, deleting the old copy first."""
        if len(secret.encode("utf-16-le")) > WINDOWS_CREDENTIAL_LIMIT_BYTES:
            raise ValueError("the secret is longer than a Windows credential allows (2,560 bytes)")
        self._refuse_in_a_test()
        service = self._service(provider_id)
        try:
            self._backend.delete_password(service, provider_id)
        except PasswordDeleteError:
            pass
        except Exception as error:
            self._raise(provider_id, error)
        try:
            self._backend.set_password(service, provider_id, secret)
        except Exception as error:
            self._raise(provider_id, error)

    def delete_secret(self, provider_id: str) -> None:
        """Remove one secret; a missing id does nothing (I8)."""
        self._refuse_in_a_test()
        try:
            self._backend.delete_password(self._service(provider_id), provider_id)
        except PasswordDeleteError:
            return
        except Exception as error:
            self._raise(provider_id, error)

    def state(self) -> KeyStoreState:
        """Ask the system password store whether it is ready, absent or locked."""
        try:
            self._backend.get_password(self._service(STATE_PROBE_ID), STATE_PROBE_ID)
        except Exception as error:
            reason = _classify(error)
            if reason == "locked":
                return KeyStoreState.LOCKED
            if reason == "absent":
                return KeyStoreState.ABSENT
            if reason == "failed":
                raise SecretStoreUnavailableError(
                    {"provider_id": STATE_PROBE_ID, "reason": "failed"}
                ) from error
            raise
        return KeyStoreState.READY

    def _refuse_in_a_test(self) -> None:
        """Stop a test that would change the real entries of the person who runs it.

        Without the master key, no saved review of that person can be read again. pytest sets
        this variable, and a program that a test starts inherits it.
        """
        if self._holds_the_real_entries and "PYTEST_CURRENT_TEST" in os.environ:
            raise RuntimeError("a test must not change the real password store")

    def _service(self, provider_id: str) -> str:
        return f"{self._service_prefix}:{provider_id}"

    @staticmethod
    def _raise(provider_id: str, error: Exception) -> NoReturn:
        reason = _classify(error)
        if reason is None:
            raise error
        raise SecretStoreUnavailableError({"provider_id": provider_id, "reason": reason}) from error
