"""Read stored JSON back into core shapes (S6-M3-T3, Q-A6).

Pydantic lives at the edge, never in `core` (O-44). Every stored shape is
the canonical JSON of `to_plain`; reading it rebuilds the shape and
compares the bytes again, so a changed name, key or type is damage.
"""

import dataclasses
import json
from collections.abc import Mapping
from typing import cast

from pydantic import BaseModel, ConfigDict, ValidationError

from clause_tracer.core import (
    AiRecord,
    StepInputs,
    StorageCorruptError,
    canonical_json_bytes,
    request_sha256,
)


class _Box[T](BaseModel):
    """One shape inside a JSON object, with bytes read as base64."""

    model_config = ConfigDict(val_json_bytes="base64")

    value: T


def encode(value: object) -> bytes:
    """Return the one stored form of a shape."""

    return canonical_json_bytes(value)


def decode[T](data: bytes, shape: type[T], *, part: str) -> T:
    """Read one stored shape back, or raise StorageCorruptError."""

    try:
        plain = json.loads(data.decode("utf-8"))
        stripped = _strip_type_names(plain)
        value = cast(
            T,
            _Box[shape].model_validate({"value": stripped}).value,  # type: ignore[valid-type]
        )
    except (UnicodeDecodeError, ValueError, TypeError, ValidationError):
        raise StorageCorruptError({"part": part}) from None
    if encode(value) != data:
        raise StorageCorruptError({"part": part})
    return value


def decode_ai_record(data: bytes, input_classes: Mapping[str, type[StepInputs]]) -> AiRecord:
    """Read one stored AI record, with its step's own input shape."""

    try:
        plain = json.loads(data.decode("utf-8"))
        step = plain["request"]["step"]
        if step not in input_classes:
            raise StorageCorruptError({"part": "ai_record", "step": step})
        inputs_plain = plain["request"]["inputs"]
        plain["request"]["inputs"] = {}
        stripped = _strip_type_names(plain)
        record = _Box[AiRecord].model_validate({"value": stripped}).value
        box = _Box[input_classes[step]]  # type: ignore[valid-type]
        inputs = cast(
            StepInputs,
            box.model_validate({"value": _strip_type_names(inputs_plain)}).value,
        )
    except (UnicodeDecodeError, ValueError, TypeError, KeyError, ValidationError):
        raise StorageCorruptError({"part": "ai_record"}) from None
    record = dataclasses.replace(record, request=dataclasses.replace(record.request, inputs=inputs))
    bytes_are_unchanged = encode(record) == data
    hash_matches_request = request_sha256(record.request) == record.request_sha256
    if not (bytes_are_unchanged and hash_matches_request):
        raise StorageCorruptError({"part": "ai_record"})
    return record


def _strip_type_names(plain: object) -> object:
    """Drop every `__type__` name, so Pydantic sees only the fields."""

    if isinstance(plain, dict):
        return {key: _strip_type_names(value) for key, value in plain.items() if key != "__type__"}
    if isinstance(plain, list):
        return [_strip_type_names(item) for item in plain]
    return plain
