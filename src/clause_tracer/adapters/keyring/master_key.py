"""Make, wrap and unwrap the master key (S6-M2-T3)."""

import re
import secrets
import unicodedata

from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.hazmat.primitives.keywrap import (
    InvalidUnwrap,
    aes_key_unwrap,
    aes_key_wrap,
)

from clause_tracer.core import (
    KeyDerivation,
    PassphraseWrap,
    StorageCorruptError,
    WrongPassphraseError,
)

MASTER_KEY_BYTES = 32
SALT_BYTES = 16
MASTER_KEY_ID = "master-key"
ARGON2_MEMORY_COST_KIB = 65536
ARGON2_ITERATIONS = 3
ARGON2_LANES = 4


def new_master_key() -> bytes:
    """Return 32 fresh random bytes."""
    return secrets.token_bytes(MASTER_KEY_BYTES)


def new_salt() -> bytes:
    """Return 16 fresh random bytes."""
    return secrets.token_bytes(SALT_BYTES)


def encode_master_key(key: bytes) -> str:
    """Return the key as 64 lower-case hex characters."""
    if len(key) != MASTER_KEY_BYTES:
        raise ValueError("a master key is 32 bytes")
    return key.hex()


def decode_master_key(text: str) -> bytes:
    """Read the key back, or raise StorageCorruptError."""
    if re.fullmatch(r"[0-9a-f]{64}", text) is None:
        raise StorageCorruptError({"part": "master_key"})
    return bytes.fromhex(text)


def wrap_master_key(master_key: bytes, passphrase: str, salt: bytes) -> PassphraseWrap:
    """Wrap the master key with a key derived from the passphrase."""
    if len(master_key) != MASTER_KEY_BYTES:
        raise ValueError("a master key is 32 bytes")
    if passphrase == "":
        raise ValueError("the passphrase is empty")
    derived = Argon2id(
        salt=salt,
        length=32,
        iterations=ARGON2_ITERATIONS,
        lanes=ARGON2_LANES,
        memory_cost=ARGON2_MEMORY_COST_KIB,
        ad=None,
        secret=None,
    ).derive(_passphrase_bytes(passphrase))
    return PassphraseWrap(
        schema_version=1,
        derivation=KeyDerivation.ARGON2ID,
        memory_cost_kib=ARGON2_MEMORY_COST_KIB,
        iterations=ARGON2_ITERATIONS,
        lanes=ARGON2_LANES,
        salt=salt,
        wrapped_key=aes_key_wrap(derived, master_key),
    )


def unwrap_master_key(wrap: PassphraseWrap, passphrase: str) -> bytes:
    """Unwrap the master key, or raise WrongPassphraseError."""
    derived = Argon2id(
        salt=wrap.salt,
        length=32,
        iterations=wrap.iterations,
        lanes=wrap.lanes,
        memory_cost=wrap.memory_cost_kib,
        ad=None,
        secret=None,
    ).derive(_passphrase_bytes(passphrase))
    try:
        return aes_key_unwrap(derived, wrap.wrapped_key)
    except InvalidUnwrap as error:
        raise WrongPassphraseError() from error


def _passphrase_bytes(passphrase: str) -> bytes:
    holds_a_surrogate = re.search(r"[\ud800-\udfff]", passphrase) is not None
    if holds_a_surrogate:
        raise ValueError("the passphrase is not valid text")
    return unicodedata.normalize("NFC", passphrase).encode("utf-8")
