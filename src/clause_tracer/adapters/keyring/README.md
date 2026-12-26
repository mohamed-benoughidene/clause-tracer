# adapters/keyring

## Purpose
Fit the system password store to the `SecretStore` port, and make, wrap and unwrap the master key.

## Spec
`docs/spec.md` sections 8 and 9.

## Input shape
Calls from `cli`, shaped by the `SecretStore` port in `core`.

- `KeyringSecretStore(*, service_prefix="clause-tracer", backend=None)` keeps each secret under the service `"<prefix>:<provider id>"` and the user name `<provider id>`. It has `get_secret(provider_id) -> str | None`, `put_secret(provider_id, secret) -> None`, `delete_secret(provider_id) -> None`, `state() -> KeyStoreState` and the `backend` property.
- `PasswordBackend` is a `Protocol` with `get_password`, `set_password` and `delete_password`. `InMemoryPasswordBackend` is a plain class for tests and the run-alone command.
- `pinned_backend() -> PasswordBackend` builds the backend class for the system: `WinVaultKeyring` on Windows, `SecretService.Keyring` on Linux, and the fail backend elsewhere.
- `new_master_key() -> bytes` returns 32 bytes; `new_salt() -> bytes` returns 16 bytes.
- `encode_master_key(key) -> str` returns 64 lower-case hex characters; `decode_master_key(text) -> bytes` reads them back.
- `wrap_master_key(master_key, passphrase, salt) -> PassphraseWrap` and `unwrap_master_key(wrap, passphrase) -> bytes` use Argon2id (64 MiB, 3 passes, 4 lanes) and AES key wrap. `MASTER_KEY_ID` is `"master-key"`; the Argon2id settings are the constants `ARGON2_MEMORY_COST_KIB`, `ARGON2_ITERATIONS` and `ARGON2_LANES`.
- Further constants: `MASTER_KEY_BYTES` (32), `SALT_BYTES` (16), `WINDOWS_CREDENTIAL_LIMIT_BYTES` (2,560), `DEFAULT_SERVICE_PREFIX` (`"clause-tracer"`), `SEPARATE_SERVICE_PREFIX` (`"clause-tracer-separate"`, for a data folder of its own) and `STATE_PROBE_ID` (`"state-probe"`, the id that `state()` reads to ask whether the store answers).

## Output shape
A secret is a `str`, or `None` when nothing is stored. `state()` returns `KeyStoreState.READY`, `ABSENT` or `LOCKED`. A wrap is a `PassphraseWrap` from `core`; its wrapped key is 40 bytes. The master key is always 32 bytes. The adapter never saves a secret in plain text.

## Errors
- `SecretStoreUnavailableError` with `context["provider_id"]` and `context["reason"]`: `"locked"` when the user closed the unlock window or the window that creates a first password store (N13a; owner, 4 Dec 2026), `"absent"` when no password store answers on this computer, `"failed"` for anything else. The adapter never falls back to a passphrase by itself.
- `WrongPassphraseError` when the passphrase does not unwrap the master key; a damaged wrapped key looks the same (C7-02).
- `StorageCorruptError` with `context["part"] == "master_key"` when the saved master key text is not 64 lower-case hex characters.
- `RuntimeError("a test must not change the real password store")` from `put_secret` and `delete_secret`, when pytest runs and the store is the real one with the default prefix.
- `ValueError("the secret is longer than a Windows credential allows (2,560 bytes)")` on every system, and `ValueError("the passphrase is empty")`, `ValueError("the passphrase is not valid text")` and `ValueError("a master key is 32 bytes")`.

## Known limits
- The frozen app is checked in stage 12 (Q-B7).
- The passphrase path is used only where Linux has no password store. Its cryptography is tested on both systems.
- The real Secret Service is tested on CI with gnome-keyring only, not on a KDE or other desktop.
- `put_secret` deletes the old secret before it sets the new one, so Windows keeps no old copy. If the app stops between the two, that secret is lost. The master key is saved once, when a store is made.
- If a computer cannot show the password store window, making a new store may stop every time with `"locked"`. This was not tested.

## Depends on
`core` only.

## Run alone
`.venv/bin/uv run python -m clause_tracer.adapters.keyring`
