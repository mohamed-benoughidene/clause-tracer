"""The lines of the engine protocol: parse one line, write one line.

Input:   one line of UTF-8 JSON, without its line ending.
Output:  a `Request` or an `Answer`; a line that does not fit raises `Fault`.
Effects: none. Writes nothing.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import NoReturn

PROTOCOL_VERSION = "1.0.0"
MAX_LINE_BYTES = 1_048_576

FRAMING_NOT_JSON = -32700
FRAMING_BAD_MESSAGE = -32600
FRAMING_UNKNOWN_METHOD = -32601
FRAMING_BAD_PARAMS = -32602
FRAMING_VERSION = -32001

_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
_MAX_ID = 64


class Fault(Exception):
    """A fault of the framing: a number, a short context and maybe an id."""

    def __init__(
        self,
        code: int,
        context: Mapping[str, str | int],
        *,
        request_id: str | None = None,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.context = dict(context)
        self.request_id = request_id


@dataclass(frozen=True, slots=True, kw_only=True)
class Request:
    """One request from the window."""

    id: str
    method: str
    params: Mapping[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class Answer:
    """One answer to an ask of the engine."""

    id: str
    result: Mapping[str, object]


def _no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _no_constants(value: str) -> NoReturn:
    raise ValueError(f"not a number: {value}")


def _read_json(line: bytes) -> object:
    try:
        text = line.decode("utf-8")
        return json.loads(
            text,
            object_pairs_hook=_no_duplicate_keys,
            parse_constant=_no_constants,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError):
        raise Fault(FRAMING_NOT_JSON, {}) from None


def parse_line(line: bytes) -> Request | Answer:
    """Parse one protocol line.

    Input:   the bytes of one line, without its line ending.
    Output:  a `Request` or an `Answer`.
    Raises:  `Fault` with the code and the context of the first problem.
    Effects: none.
    """

    if len(line) > MAX_LINE_BYTES:
        raise Fault(FRAMING_BAD_MESSAGE, {"reason": "line_too_long"})
    data = _read_json(line)
    if not isinstance(data, dict):
        raise Fault(FRAMING_BAD_MESSAGE, {"reason": "not_an_object"})
    version = data.get("protocol_version")
    if not isinstance(version, str) or _VERSION.fullmatch(version) is None:
        raise Fault(FRAMING_BAD_MESSAGE, {"reason": "no_version"})
    kind = data.get("type")
    if kind not in ("request", "answer"):
        raise Fault(FRAMING_BAD_MESSAGE, {"reason": "bad_type"})
    request_id = data.get("id")
    if not isinstance(request_id, str) or not request_id or len(request_id) > _MAX_ID:
        raise Fault(FRAMING_BAD_MESSAGE, {"reason": "bad_id"})
    if kind == "request":
        parsed: Request | Answer = _request(data, request_id)
    else:
        parsed = _answer(data, request_id)
    if version.split(".")[0] != PROTOCOL_VERSION.split(".")[0]:
        raise Fault(
            FRAMING_VERSION,
            {"engine": PROTOCOL_VERSION, "window": version},
            request_id=request_id,
        )
    return parsed


def _request(data: Mapping[str, object], request_id: str) -> Request:
    method = data.get("method")
    if not isinstance(method, str):
        raise Fault(FRAMING_BAD_MESSAGE, {"reason": "bad_method"}, request_id=request_id)
    params = data.get("params", {})
    if not isinstance(params, dict):
        raise Fault(FRAMING_BAD_PARAMS, {}, request_id=request_id)
    return Request(id=request_id, method=method, params=params)


def _answer(data: Mapping[str, object], request_id: str) -> Answer:
    result = data.get("result")
    if not isinstance(result, dict):
        raise Fault(FRAMING_BAD_MESSAGE, {"reason": "bad_result"}, request_id=request_id)
    return Answer(id=request_id, result=result)


def encode_line(message: Mapping[str, object]) -> bytes:
    """Write one protocol line.

    Input:   the message, with or without `protocol_version`.
    Output:  the UTF-8 bytes of one sorted-key JSON object and a newline.
    Raises:  `ValueError` when the line is too long, or holds a NaN.
    Effects: none.
    """

    body: dict[str, object] = dict(message)
    body.setdefault("protocol_version", PROTOCOL_VERSION)
    text = json.dumps(
        body,
        sort_keys=True,
        ensure_ascii=True,
        allow_nan=False,
        separators=(",", ":"),
    )
    line = text.encode("utf-8") + b"\n"
    if len(line) > MAX_LINE_BYTES:
        raise ValueError("message too long")
    return line
