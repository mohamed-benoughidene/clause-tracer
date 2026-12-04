"""The SecretStore inside the encrypted file (S6-M3-T7, N13 b).

Used only when there is no system password store. The API key lives in the
encrypted file, never in a plain or second file (Spec 8.3).
"""

import re

import sqlcipher3

from clause_tracer.adapters.storage.database import Database
from clause_tracer.core import SecretStoreUnavailableError


class SqlCipherSecretStore:
    """Keep API keys in the encrypted file."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def get_secret(self, provider_id: str) -> str | None:
        """Read one stored secret, or None."""

        try:
            rows = self._database.execute(
                "SELECT secret FROM secrets WHERE provider_id = ?", (provider_id,)
            )
        except sqlcipher3.Error:
            raise SecretStoreUnavailableError(
                {"provider_id": provider_id, "reason": "failed"}
            ) from None
        if not rows:
            return None
        return str(rows[0][0])

    def put_secret(self, provider_id: str, secret: str) -> None:
        """Store one secret, replacing any stored one."""

        holds_a_surrogate = re.search(r"[\ud800-\udfff]", secret) is not None
        if holds_a_surrogate:
            raise ValueError("the secret is not valid text")
        try:
            self._database.execute(
                "INSERT INTO secrets (provider_id, secret) VALUES (?, ?) "
                "ON CONFLICT (provider_id) DO UPDATE SET secret = excluded.secret",
                (provider_id, secret),
            )
        except sqlcipher3.Error:
            raise SecretStoreUnavailableError(
                {"provider_id": provider_id, "reason": "failed"}
            ) from None

    def delete_secret(self, provider_id: str) -> None:
        """Remove one secret; a missing id does nothing (I8)."""

        try:
            self._database.execute("DELETE FROM secrets WHERE provider_id = ?", (provider_id,))
        except sqlcipher3.Error:
            raise SecretStoreUnavailableError(
                {"provider_id": provider_id, "reason": "failed"}
            ) from None
