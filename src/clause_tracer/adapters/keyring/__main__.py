"""Run the keyring adapter alone: python -m clause_tracer.adapters.keyring."""

from clause_tracer.adapters.keyring import (
    InMemoryPasswordBackend,
    KeyringSecretStore,
    pinned_backend,
    unwrap_master_key,
    wrap_master_key,
)

SAMPLE_MASTER_KEY = bytes(range(32))
SAMPLE_SALT = bytes(range(100, 116))
SAMPLE_PASSPHRASE = "sample passphrase"
SAMPLE_PROVIDER_ID = "openrouter"
SAMPLE_SECRET = "sk-test"


def main() -> int:
    """Show the pinned backend and the key and secret paths, with no real key."""
    backend = pinned_backend()
    backend_name = f"{type(backend).__module__}.{type(backend).__qualname__}"
    print(f"pinned backend on this system: {backend_name}")
    wrap = wrap_master_key(SAMPLE_MASTER_KEY, SAMPLE_PASSPHRASE, SAMPLE_SALT)
    unwrapped = unwrap_master_key(wrap, SAMPLE_PASSPHRASE)
    unwrapped_note = "matches" if unwrapped == SAMPLE_MASTER_KEY else "does not match"
    print(
        f"master key: {len(SAMPLE_MASTER_KEY)} bytes; "
        f"wrapped: {len(wrap.wrapped_key)} bytes; unwrapped: {unwrapped_note}"
    )
    store = KeyringSecretStore(backend=InMemoryPasswordBackend())
    store.put_secret(SAMPLE_PROVIDER_ID, SAMPLE_SECRET)
    store.get_secret(SAMPLE_PROVIDER_ID)
    store.delete_secret(SAMPLE_PROVIDER_ID)
    print("in-memory key store: put, get and delete work")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
