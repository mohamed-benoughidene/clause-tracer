"""Where the master key comes from, and the passphrase that wraps it (S6-M2-T2)."""

import base64
import binascii
import json
from dataclasses import dataclass
from typing import Any, Final, cast

from clause_tracer.core.enums import KeyDerivation, KeySource
from clause_tracer.core.errors import SchemaTooNewError, StorageCorruptError

_KNOWN_VERSION: Final = 1
_MIN_MEMORY_COST_KIB: Final = 65_536
_MAX_MEMORY_COST_KIB: Final = 1_048_576
_MIN_ITERATIONS: Final = 3
_MAX_ITERATIONS: Final = 10
_LANES: Final = 4

_RECORD_KEYS: Final[frozenset[str]] = frozenset({"schema_version", "source", "passphrase_wrap"})
_WRAP_KEYS: Final[frozenset[str]] = frozenset(
    {
        "schema_version",
        "derivation",
        "memory_cost_kib",
        "iterations",
        "lanes",
        "salt",
        "wrapped_key",
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class PassphraseWrap:
    """The master key wrapped by a passphrase, with the settings that unwrap it."""

    schema_version: int
    derivation: KeyDerivation
    memory_cost_kib: int
    iterations: int
    lanes: int
    salt: bytes
    wrapped_key: bytes

    def __post_init__(self) -> None:
        if len(self.salt) != 16:
            raise ValueError("the salt is 16 bytes")
        if len(self.wrapped_key) != 40:
            raise ValueError("a wrapped master key is 40 bytes")
        memory_is_allowed = _MIN_MEMORY_COST_KIB <= self.memory_cost_kib <= _MAX_MEMORY_COST_KIB
        if not memory_is_allowed:
            raise ValueError("the memory cost is outside 65,536 to 1,048,576 KiB")
        iterations_are_allowed = _MIN_ITERATIONS <= self.iterations <= _MAX_ITERATIONS
        if not iterations_are_allowed:
            raise ValueError("the iterations are outside 3 to 10")
        if self.lanes != _LANES:
            raise ValueError("the lanes are not 4")


@dataclass(frozen=True, slots=True, kw_only=True)
class KeySourceRecord:
    """Where the master key comes from, recorded once when the store is made."""

    schema_version: int
    source: KeySource
    passphrase_wrap: PassphraseWrap | None

    def __post_init__(self) -> None:
        has_wrap = self.passphrase_wrap is not None
        wrap_is_missing = self.source is KeySource.PASSPHRASE and not has_wrap
        if wrap_is_missing:
            raise ValueError("a passphrase source needs its wrapped key")
        wrap_is_unexpected = self.source is KeySource.SYSTEM_KEY_STORE and has_wrap
        if wrap_is_unexpected:
            raise ValueError("a key store source has no wrapped key")


def key_source_to_bytes(record: KeySourceRecord) -> bytes:
    """Return the record as canonical JSON bytes."""
    wrap = record.passphrase_wrap
    payload: dict[str, object] = {
        "schema_version": record.schema_version,
        "source": record.source.value,
        "passphrase_wrap": None
        if wrap is None
        else {
            "schema_version": wrap.schema_version,
            "derivation": wrap.derivation.value,
            "memory_cost_kib": wrap.memory_cost_kib,
            "iterations": wrap.iterations,
            "lanes": wrap.lanes,
            "salt": base64.b64encode(wrap.salt).decode("ascii"),
            "wrapped_key": base64.b64encode(wrap.wrapped_key).decode("ascii"),
        },
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(
        "utf-8"
    )


def key_source_from_bytes(data: bytes) -> KeySourceRecord:
    """Read the record back, or raise StorageCorruptError or SchemaTooNewError."""
    try:
        return _parse(data)
    except (
        binascii.Error,
        json.JSONDecodeError,
        RecursionError,
        TypeError,
        UnicodeDecodeError,
        ValueError,
    ) as error:
        raise StorageCorruptError({"part": "key_source"}) from error


def _parse(data: bytes) -> KeySourceRecord:
    parsed = json.loads(
        data.decode("utf-8"),
        object_pairs_hook=_no_repeated_keys,
        parse_constant=_reject_constant,
    )
    record = _object(parsed)
    _check_version(record)
    _check_keys(record, _RECORD_KEYS)
    raw_wrap = record["passphrase_wrap"]
    wrap: PassphraseWrap | None = None
    if raw_wrap is not None:
        wrap_object = _object(raw_wrap)
        _check_version(wrap_object)
        _check_keys(wrap_object, _WRAP_KEYS)
        wrap = PassphraseWrap(
            schema_version=_int(wrap_object, "schema_version"),
            derivation=KeyDerivation(_text(wrap_object, "derivation")),
            memory_cost_kib=_int(wrap_object, "memory_cost_kib"),
            iterations=_int(wrap_object, "iterations"),
            lanes=_int(wrap_object, "lanes"),
            salt=_bytes(wrap_object, "salt"),
            wrapped_key=_bytes(wrap_object, "wrapped_key"),
        )
    return KeySourceRecord(
        schema_version=_int(record, "schema_version"),
        source=KeySource(_text(record, "source")),
        passphrase_wrap=wrap,
    )


def _no_repeated_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"the key {key} is repeated")
        result[key] = value
    return result


def _reject_constant(text: str) -> Any:
    raise ValueError(f"the constant {text} is not allowed")


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError("a key source object is not an object")
    if not all(isinstance(key, str) for key in value):
        raise ValueError("a key source key is not text")
    return cast("dict[str, object]", value)


def _check_version(value: dict[str, object]) -> None:
    """Refuse a version this code does not know, before the keys are checked."""
    if "schema_version" not in value:
        raise ValueError("a key source object has no schema_version")
    found = _int(value, "schema_version")
    if found > _KNOWN_VERSION:
        raise SchemaTooNewError({"part": "key_source", "found": found, "known": _KNOWN_VERSION})
    if found < _KNOWN_VERSION:
        raise ValueError("the schema version is below 1")


def _check_keys(value: dict[str, object], expected: frozenset[str]) -> None:
    if set(value) != expected:
        raise ValueError("a key source object has a missing or an extra key")


def _int(value: dict[str, object], key: str) -> int:
    item = value[key]
    if type(item) is not int:
        raise ValueError(f"{key} is not an int")
    return item


def _text(value: dict[str, object], key: str) -> str:
    item = value[key]
    if not isinstance(item, str):
        raise ValueError(f"{key} is not text")
    return item


def _bytes(value: dict[str, object], key: str) -> bytes:
    return base64.b64decode(_text(value, key), validate=True)
