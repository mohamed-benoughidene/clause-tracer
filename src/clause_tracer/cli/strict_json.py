"""The strict JSON gate (S6-M4-T4; Spec 8.4).

A file the user loads is untrusted text. This gate refuses what the
standard parser would accept too loosely: duplicate keys, NaN and the
infinities, a byte order mark, and text too deep to read. Every refusal
names a reason and never holds the data (I9).
"""

import json
import math

MAX_INT_DIGITS = 100  # [Assumption]


class StrictJsonError(ValueError):
    """A JSON text the app refuses. The message is the reason only."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def load_strict_json(data: bytes) -> object:
    """Read one JSON text strictly, or raise StrictJsonError."""

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise StrictJsonError("not_utf8") from None
    if text.startswith("\ufeff"):
        raise StrictJsonError("not_json")
    try:
        value = json.loads(
            text,
            object_pairs_hook=_no_duplicate_keys,
            parse_constant=_refuse_constant,
            parse_float=_finite_float,
            parse_int=_bounded_int,
        )
    except json.JSONDecodeError:
        raise StrictJsonError("not_json") from None
    except RecursionError:
        raise StrictJsonError("too_deep") from None
    _refuse_lone_surrogates(value)
    return value


def _bounded_int(text: str) -> int:
    if len(text.lstrip("-")) > MAX_INT_DIGITS:
        raise StrictJsonError("number_too_long")
    return int(text)


def _refuse_lone_surrogates(value: object) -> None:
    pending: list[object] = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, str):
            try:
                item.encode()
            except UnicodeEncodeError:
                raise StrictJsonError("lone_surrogate") from None
        elif isinstance(item, dict):
            pending.extend(item.keys())
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)


def _no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise StrictJsonError("duplicate_key")
        result[key] = value
    return result


def _refuse_constant(name: str) -> object:
    raise StrictJsonError("not_finite")


def _finite_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise StrictJsonError("not_finite")
    return value
