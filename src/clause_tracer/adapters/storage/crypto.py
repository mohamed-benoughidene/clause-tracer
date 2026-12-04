"""Keys and sealed blobs for the encrypted store (S6-M3-T4).

Two keys come from the master key with HKDF-SHA256: one opens the
SQLCipher file, one wraps the review keys (open question 5). Each review
key seals everything of that review (open question 4).
"""

import json
import os
from typing import Final

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.keywrap import (
    InvalidUnwrap,
    aes_key_unwrap,
    aes_key_wrap,
)

from clause_tracer.core import ReviewId, StorageCorruptError

PAGE_KEY_INFO: Final = b"clause-tracer/sqlcipher-page-key/v1"
WRAP_KEY_INFO: Final = b"clause-tracer/review-key-wrap/v1"


def derive_keys(master_key: bytes) -> tuple[bytes, bytes]:
    """Make the page key and the wrap key from the master key (open question 5)."""

    if len(master_key) != 32:
        raise ValueError("the master key is 32 bytes")
    page_key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=PAGE_KEY_INFO).derive(
        master_key
    )
    wrap_key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=WRAP_KEY_INFO).derive(
        master_key
    )
    return page_key, wrap_key


def new_review_key() -> bytes:
    """Make a random 32-byte key for one review."""

    return AESGCM.generate_key(bit_length=256)


def wrap_review_key(wrap_key: bytes, review_key: bytes) -> bytes:
    """Wrap one review key with the wrap key."""

    return aes_key_wrap(wrap_key, review_key)


def unwrap_review_key(wrap_key: bytes, wrapped: bytes) -> bytes:
    """Unwrap one review key, or raise StorageCorruptError."""

    try:
        return aes_key_unwrap(wrap_key, wrapped)
    except InvalidUnwrap:
        raise StorageCorruptError({"part": "review_key"}) from None


def associated_data(table: str, review_id: ReviewId, item_id: str, schema_version: int) -> bytes:
    """Bind one blob to its table, review, item and schema version."""

    return json.dumps(
        [table, review_id, item_id, schema_version],
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def seal(review_key: bytes, aad: bytes, plaintext: bytes) -> bytes:
    """Seal a blob with a fresh 12-byte nonce in front."""

    nonce = os.urandom(12)
    return nonce + AESGCM(review_key).encrypt(nonce, plaintext, aad)


def open_sealed(review_key: bytes, aad: bytes, blob: bytes) -> bytes:
    """Open a sealed blob, or raise StorageCorruptError."""

    if len(blob) < 28:
        raise StorageCorruptError({"part": "blob"})
    try:
        return AESGCM(review_key).decrypt(blob[:12], blob[12:], aad)
    except InvalidTag:
        raise StorageCorruptError({"part": "blob"}) from None
