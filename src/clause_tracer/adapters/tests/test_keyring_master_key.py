"""The master key and the passphrase wrap (S6-M2-T3)."""

import base64
import dataclasses

import pytest

from clause_tracer.adapters.keyring.master_key import (
    decode_master_key,
    encode_master_key,
    new_master_key,
    new_salt,
    unwrap_master_key,
    wrap_master_key,
)
from clause_tracer.core import (
    KeyDerivation,
    KeySource,
    KeySourceRecord,
    StorageCorruptError,
    WrongPassphraseError,
    key_source_to_bytes,
)

SAMPLE_KEY = bytes(range(32))
SAMPLE_SALT = bytes(range(100, 116))
SAMPLE_PASSPHRASE = "sample passphrase"


def test_new_master_key_is_32_random_bytes() -> None:
    first = new_master_key()
    second = new_master_key()
    assert len(first) == 32
    assert first != second


def test_new_salt_is_16_bytes() -> None:
    assert len(new_salt()) == 16


def test_master_key_hex_round_trips() -> None:
    text = encode_master_key(SAMPLE_KEY)
    assert text == SAMPLE_KEY.hex()
    assert decode_master_key(text) == SAMPLE_KEY


def test_encode_refuses_a_short_key() -> None:
    with pytest.raises(ValueError, match="a master key is 32 bytes"):
        encode_master_key(bytes(31))


@pytest.mark.parametrize("text", [SAMPLE_KEY.hex().upper(), "00" * 31])
def test_decode_refuses_upper_case_or_short_text(text: str) -> None:
    with pytest.raises(StorageCorruptError) as raised:
        decode_master_key(text)
    assert raised.value.context["part"] == "master_key"


def test_wrap_then_unwrap_gives_the_key() -> None:
    wrap = wrap_master_key(SAMPLE_KEY, SAMPLE_PASSPHRASE, SAMPLE_SALT)
    assert unwrap_master_key(wrap, SAMPLE_PASSPHRASE) == SAMPLE_KEY


def test_wrap_records_the_settings() -> None:
    wrap = wrap_master_key(SAMPLE_KEY, SAMPLE_PASSPHRASE, SAMPLE_SALT)
    assert wrap.memory_cost_kib == 65536
    assert wrap.iterations == 3
    assert wrap.lanes == 4
    assert wrap.derivation is KeyDerivation.ARGON2ID
    assert wrap.salt == SAMPLE_SALT
    assert len(wrap.wrapped_key) == 40
    assert SAMPLE_KEY not in wrap.wrapped_key


def test_wrong_passphrase_raises() -> None:
    wrap = wrap_master_key(SAMPLE_KEY, SAMPLE_PASSPHRASE, SAMPLE_SALT)
    with pytest.raises(WrongPassphraseError) as raised:
        unwrap_master_key(wrap, "sample passphrasE")
    assert raised.value.context == {}


def test_damaged_wrap_raises() -> None:
    wrap = wrap_master_key(SAMPLE_KEY, SAMPLE_PASSPHRASE, SAMPLE_SALT)
    damaged = dataclasses.replace(wrap, wrapped_key=wrap.wrapped_key[:-1] + b"\x00")
    with pytest.raises(WrongPassphraseError):
        unwrap_master_key(damaged, SAMPLE_PASSPHRASE)


def test_same_passphrase_in_two_unicode_forms() -> None:
    wrap = wrap_master_key(SAMPLE_KEY, "caf\u00e9", SAMPLE_SALT)
    assert unwrap_master_key(wrap, "cafe\u0301") == SAMPLE_KEY


def test_empty_passphrase_is_refused() -> None:
    with pytest.raises(ValueError, match="the passphrase is empty"):
        wrap_master_key(SAMPLE_KEY, "", SAMPLE_SALT)


def test_saved_bytes_hold_no_plain_secret() -> None:
    record = KeySourceRecord(
        schema_version=1,
        source=KeySource.PASSPHRASE,
        passphrase_wrap=wrap_master_key(SAMPLE_KEY, SAMPLE_PASSPHRASE, SAMPLE_SALT),
    )
    data = key_source_to_bytes(record)
    assert SAMPLE_PASSPHRASE.encode("utf-8") not in data
    assert SAMPLE_KEY not in data
    assert SAMPLE_KEY.hex().encode("ascii") not in data
    assert base64.b64encode(SAMPLE_KEY) not in data


def test_passphrase_that_is_not_valid_text_is_refused() -> None:
    wrap = wrap_master_key(SAMPLE_KEY, SAMPLE_PASSPHRASE, SAMPLE_SALT)
    with pytest.raises(ValueError, match="the passphrase is not valid text") as raised:
        wrap_master_key(SAMPLE_KEY, "bad\udcff", SAMPLE_SALT)
    assert type(raised.value) is ValueError
    assert raised.value.__context__ is None
    with pytest.raises(ValueError, match="the passphrase is not valid text"):
        unwrap_master_key(wrap, "bad\udcff")
