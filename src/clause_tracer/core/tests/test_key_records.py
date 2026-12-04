"""The key-source shapes and their bytes (S6-M2-T2)."""

import base64
import dataclasses
import typing
from typing import Any

import pytest

from clause_tracer.core import (
    KeyDerivation,
    KeySource,
    KeySourceRecord,
    PassphraseWrap,
    SchemaTooNewError,
    StorageCorruptError,
    key_source_from_bytes,
    key_source_to_bytes,
)

SAMPLE_SALT = bytes(range(100, 116))


def _wrap(**changes: Any) -> PassphraseWrap:
    wrap = PassphraseWrap(
        schema_version=1,
        derivation=KeyDerivation.ARGON2ID,
        memory_cost_kib=65536,
        iterations=3,
        lanes=4,
        salt=SAMPLE_SALT,
        wrapped_key=bytes(40),
    )
    return dataclasses.replace(wrap, **changes)


def _passphrase_record() -> KeySourceRecord:
    return KeySourceRecord(schema_version=1, source=KeySource.PASSPHRASE, passphrase_wrap=_wrap())


def test_salt_must_be_16_bytes() -> None:
    with pytest.raises(ValueError, match="the salt is 16 bytes"):
        _wrap(salt=bytes(15))


def test_wrapped_key_must_be_40_bytes() -> None:
    with pytest.raises(ValueError, match="a wrapped master key is 40 bytes"):
        _wrap(wrapped_key=bytes(32))


def test_passphrase_source_needs_a_wrap() -> None:
    with pytest.raises(ValueError, match="a passphrase source needs its wrapped key"):
        KeySourceRecord(schema_version=1, source=KeySource.PASSPHRASE, passphrase_wrap=None)


def test_key_store_source_has_no_wrap() -> None:
    with pytest.raises(ValueError, match="a key store source has no wrapped key"):
        KeySourceRecord(
            schema_version=1,
            source=KeySource.SYSTEM_KEY_STORE,
            passphrase_wrap=_wrap(),
        )


def test_passphrase_record_round_trips() -> None:
    record = _passphrase_record()
    assert key_source_from_bytes(key_source_to_bytes(record)) == record


def test_key_store_record_round_trips() -> None:
    record = KeySourceRecord(
        schema_version=1, source=KeySource.SYSTEM_KEY_STORE, passphrase_wrap=None
    )
    assert key_source_from_bytes(key_source_to_bytes(record)) == record


def test_key_store_record_bytes() -> None:
    record = KeySourceRecord(
        schema_version=1, source=KeySource.SYSTEM_KEY_STORE, passphrase_wrap=None
    )
    assert (
        key_source_to_bytes(record)
        == b'{"passphrase_wrap":null,"schema_version":1,"source":"system_key_store"}'
    )


def _holds_text(field_type: object) -> bool:
    if field_type is str:
        return True
    return any(_holds_text(argument) for argument in typing.get_args(field_type))


def test_records_hold_no_text_field() -> None:
    for shape in (PassphraseWrap, KeySourceRecord):
        for field_type in typing.get_type_hints(shape).values():
            assert not _holds_text(field_type)


def _corrupt(base: bytes, old: bytes, new: bytes) -> bytes:
    assert old in base
    return base.replace(old, new, 1)


def _refused(data: bytes) -> None:
    with pytest.raises(StorageCorruptError) as raised:
        key_source_from_bytes(data)
    assert raised.value.context["part"] == "key_source"


def test_repeated_key_is_refused() -> None:
    _refused(_corrupt(key_source_to_bytes(_passphrase_record()), b"{", b'{"schema_version":1,'))


def test_nan_is_refused() -> None:
    _refused(
        _corrupt(key_source_to_bytes(_passphrase_record()), b'"iterations":3', b'"iterations":NaN')
    )


def test_extra_key_is_refused() -> None:
    _refused(_corrupt(key_source_to_bytes(_passphrase_record()), b"{", b'{"extra":1,'))


def test_missing_key_is_refused() -> None:
    _refused(_corrupt(key_source_to_bytes(_passphrase_record()), b'"schema_version":1,', b""))


def test_bool_is_not_an_int() -> None:
    _refused(_corrupt(key_source_to_bytes(_passphrase_record()), b'"lanes":4', b'"lanes":true'))


def test_unknown_source_is_refused() -> None:
    _refused(
        _corrupt(
            key_source_to_bytes(_passphrase_record()),
            b'"source":"passphrase"',
            b'"source":"unknown"',
        )
    )


def test_bad_base64_is_refused() -> None:
    salt = base64.b64encode(SAMPLE_SALT)
    _refused(_corrupt(key_source_to_bytes(_passphrase_record()), salt, b"***"))


def test_short_salt_in_bytes_is_refused() -> None:
    salt = base64.b64encode(SAMPLE_SALT)
    short = base64.b64encode(bytes(15))
    _refused(_corrupt(key_source_to_bytes(_passphrase_record()), salt, short))


def test_not_utf8_is_refused() -> None:
    _refused(b"\xff" + key_source_to_bytes(_passphrase_record()))


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"memory_cost_kib": 65_535}, "the memory cost is outside"),
        ({"memory_cost_kib": 1_048_577}, "the memory cost is outside"),
        ({"iterations": 2}, "the iterations are outside"),
        ({"iterations": 11}, "the iterations are outside"),
        ({"lanes": 3}, "the lanes are not 4"),
        ({"lanes": 5}, "the lanes are not 4"),
    ],
)
def test_settings_outside_the_limits_are_refused(changes: dict[str, int], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        _wrap(**changes)


def test_settings_at_the_largest_limits_are_accepted() -> None:
    wrap = _wrap(memory_cost_kib=1_048_576, iterations=10)
    assert wrap.iterations == 10


def test_setting_outside_the_limits_in_bytes_is_damaged() -> None:
    _refused(
        _corrupt(key_source_to_bytes(_passphrase_record()), b'"iterations":3', b'"iterations":-1')
    )


def _too_new(data: bytes) -> None:
    with pytest.raises(SchemaTooNewError) as raised:
        key_source_from_bytes(data)
    assert raised.value.context == {"part": "key_source", "found": 2, "known": 1}


_RECORD_VERSION = b'"schema_version":1,"source"'
_WRAP_VERSION = b'"salt":"ZGVmZ2hpamtsbW5vcHFycw==","schema_version":1'


def test_newer_record_with_a_new_key_is_too_new() -> None:
    data = _corrupt(
        key_source_to_bytes(_passphrase_record()),
        _RECORD_VERSION,
        b'"schema_version":2,"added":0,"source"',
    )
    _too_new(data)


def test_newer_wrap_with_a_new_key_is_too_new() -> None:
    data = _corrupt(
        key_source_to_bytes(_passphrase_record()),
        _WRAP_VERSION,
        b'"salt":"ZGVmZ2hpamtsbW5vcHFycw==","schema_version":2,"added":0',
    )
    _too_new(data)


@pytest.mark.parametrize("version", [b"0", b"true", b'"1"'])
def test_version_below_1_or_not_an_int_is_damaged(version: bytes) -> None:
    _refused(
        _corrupt(
            key_source_to_bytes(_passphrase_record()),
            _RECORD_VERSION,
            b'"schema_version":' + version + b',"source"',
        )
    )


def test_deeply_nested_bytes_are_damaged() -> None:
    _refused(b"[" * 200_000)
