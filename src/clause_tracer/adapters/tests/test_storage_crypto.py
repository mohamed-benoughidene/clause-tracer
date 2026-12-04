"""Keys and sealed blobs (S6-M3-T4, open questions 4 and 5)."""

import pytest

from clause_tracer.adapters.storage.crypto import (
    associated_data,
    derive_keys,
    new_review_key,
    open_sealed,
    seal,
    unwrap_review_key,
    wrap_review_key,
)
from clause_tracer.core import ReviewId, StorageCorruptError

SAMPLE_KEY = bytes(range(32))
CANARY = "Kestrel7Canary"


def test_derive_keys_gives_two_different_keys() -> None:
    page_key, wrap_key = derive_keys(SAMPLE_KEY)
    assert len(page_key) == 32
    assert len(wrap_key) == 32
    assert page_key != wrap_key
    assert page_key != SAMPLE_KEY
    assert wrap_key != SAMPLE_KEY
    assert derive_keys(SAMPLE_KEY) == (page_key, wrap_key)


def test_short_master_key_raises() -> None:
    with pytest.raises(ValueError, match="the master key is 32 bytes"):
        derive_keys(bytes(31))


def test_review_key_wraps_and_unwraps() -> None:
    wrap_key = derive_keys(SAMPLE_KEY)[1]
    review_key = new_review_key()
    wrapped = wrap_review_key(wrap_key, review_key)
    assert len(wrapped) == 40
    assert unwrap_review_key(wrap_key, wrapped) == review_key


def test_wrong_wrap_key_is_corrupt() -> None:
    wrapped = wrap_review_key(derive_keys(SAMPLE_KEY)[1], new_review_key())
    other_wrap_key = derive_keys(bytes(32))[1]
    with pytest.raises(StorageCorruptError) as raised:
        unwrap_review_key(other_wrap_key, wrapped)
    assert dict(raised.value.context) == {"part": "review_key"}


def test_sealed_blob_opens() -> None:
    review_key = new_review_key()
    aad = associated_data("records", ReviewId("review-1"), "rec-1", 1)
    plaintext = b"Payment is due in 30 days."
    blob = seal(review_key, aad, plaintext)
    assert open_sealed(review_key, aad, blob) == plaintext
    assert len(blob) == 12 + 16 + len(plaintext)
    canary_blob = seal(review_key, aad, CANARY.encode())
    assert CANARY.encode() not in canary_blob


def test_two_seals_differ() -> None:
    review_key = new_review_key()
    aad = associated_data("records", ReviewId("review-1"), "rec-1", 1)
    assert seal(review_key, aad, b"same") != seal(review_key, aad, b"same")


def test_each_part_of_the_associated_data_is_checked() -> None:
    review_key = new_review_key()
    aad = associated_data("records", ReviewId("review-1"), "rec-1", 1)
    blob = seal(review_key, aad, b"x")
    others = (
        associated_data("position_checks", ReviewId("review-1"), "rec-1", 1),
        associated_data("records", ReviewId("review-2"), "rec-1", 1),
        associated_data("records", ReviewId("review-1"), "rec-2", 1),
        associated_data("records", ReviewId("review-1"), "rec-1", 2),
    )
    for other in others:
        with pytest.raises(StorageCorruptError) as raised:
            open_sealed(review_key, other, blob)
        assert dict(raised.value.context) == {"part": "blob"}


def test_ids_with_a_bar_do_not_collide() -> None:
    assert associated_data("records", ReviewId("a|b"), "c", 1) != associated_data(
        "records", ReviewId("a"), "b|c", 1
    )


def test_changed_byte_is_corrupt() -> None:
    review_key = new_review_key()
    aad = associated_data("records", ReviewId("review-1"), "rec-1", 1)
    blob = bytearray(seal(review_key, aad, b"x"))
    blob[-1] ^= 0xFF
    with pytest.raises(StorageCorruptError) as raised:
        open_sealed(review_key, aad, bytes(blob))
    assert dict(raised.value.context) == {"part": "blob"}


def test_short_blob_is_corrupt() -> None:
    review_key = new_review_key()
    aad = associated_data("records", ReviewId("review-1"), "rec-1", 1)
    with pytest.raises(StorageCorruptError) as raised:
        open_sealed(review_key, aad, bytes(27))
    assert dict(raised.value.context) == {"part": "blob"}
