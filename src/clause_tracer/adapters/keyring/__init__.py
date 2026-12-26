"""Adapter for the system password store for the API key and encryption key.

Implements a port defined in core (Spec section 8).
"""

from clause_tracer.adapters.keyring.master_key import (
    ARGON2_ITERATIONS,
    ARGON2_LANES,
    ARGON2_MEMORY_COST_KIB,
    MASTER_KEY_BYTES,
    MASTER_KEY_ID,
    SALT_BYTES,
    decode_master_key,
    encode_master_key,
    new_master_key,
    new_salt,
    unwrap_master_key,
    wrap_master_key,
)
from clause_tracer.adapters.keyring.memory_backend import InMemoryPasswordBackend
from clause_tracer.adapters.keyring.store import (
    DEFAULT_SERVICE_PREFIX,
    SEPARATE_SERVICE_PREFIX,
    STATE_PROBE_ID,
    WINDOWS_CREDENTIAL_LIMIT_BYTES,
    KeyringSecretStore,
    PasswordBackend,
    pinned_backend,
)

__all__: list[str] = [
    "ARGON2_ITERATIONS",
    "ARGON2_LANES",
    "ARGON2_MEMORY_COST_KIB",
    "DEFAULT_SERVICE_PREFIX",
    "InMemoryPasswordBackend",
    "KeyringSecretStore",
    "MASTER_KEY_BYTES",
    "MASTER_KEY_ID",
    "PasswordBackend",
    "SALT_BYTES",
    "SEPARATE_SERVICE_PREFIX",
    "STATE_PROBE_ID",
    "WINDOWS_CREDENTIAL_LIMIT_BYTES",
    "decode_master_key",
    "encode_master_key",
    "new_master_key",
    "new_salt",
    "pinned_backend",
    "unwrap_master_key",
    "wrap_master_key",
]
