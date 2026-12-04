"""An in-memory password backend for tests and run-alone commands (S6-M2-T4)."""

from keyring.errors import PasswordDeleteError


class InMemoryPasswordBackend:
    """A plain password backend, never a keyring backend subclass."""

    def __init__(self) -> None:
        self._passwords: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        """Return the stored password, or None."""
        return self._passwords.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        """Store one password."""
        self._passwords[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        """Remove one password, or raise when it is missing."""
        try:
            del self._passwords[(service, username)]
        except KeyError:
            raise PasswordDeleteError("No such password!") from None
