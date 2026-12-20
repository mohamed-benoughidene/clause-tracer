"""The lines of the engine protocol, from the shell's side.

Input:   a request, an answer, or one line of UTF-8 JSON.
Output:  the bytes of one line, or an `Incoming` message.
Raises:  `ValueError` for a line over the limit; `ProtocolFault` for a bad line.
Effects: none.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Literal, cast

PROTOCOL_VERSION: Final = "1.0.0"
MAX_LINE_BYTES: Final = 1_048_576

_KINDS: Final = ("response", "error", "event", "ask")


class ProtocolFault(Exception):
    """A line from the engine that does not fit the protocol."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class Incoming:
    """One parsed message from the engine."""

    kind: Literal["response", "error", "event", "ask"]
    body: Mapping[str, object]


def _encode(message: Mapping[str, object]) -> bytes:
    text = json.dumps(
        message,
        sort_keys=True,
        ensure_ascii=True,
        allow_nan=False,
        separators=(",", ":"),
    )
    line = text.encode("utf-8") + b"\n"
    if len(line) > MAX_LINE_BYTES:
        raise ValueError("line too long")
    return line


def encode_request(request_id: str, method: str, params: Mapping[str, object]) -> bytes:
    """Write one request line."""
    return _encode(
        {
            "protocol_version": PROTOCOL_VERSION,
            "type": "request",
            "id": request_id,
            "method": method,
            "params": dict(params),
        }
    )


def encode_answer(ask_id: str, result: Mapping[str, object]) -> bytes:
    """Write one answer line."""
    return _encode(
        {
            "protocol_version": PROTOCOL_VERSION,
            "type": "answer",
            "id": ask_id,
            "result": dict(result),
        }
    )


def _first_number(version: str) -> int | None:
    head = version.split(".", 1)[0]
    return int(head) if head.isdigit() else None


def parse_incoming(line: bytes) -> Incoming:
    """Parse one line from the engine.

    Raises `ProtocolFault` with `not_json`, `bad_type` or `bad_version`.
    """
    try:
        data = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ProtocolFault("not_json") from None
    if not isinstance(data, dict):
        raise ProtocolFault("not_json")
    kind = data.get("type")
    if kind not in _KINDS:
        raise ProtocolFault("bad_type")
    version = data.get("protocol_version")
    if not isinstance(version, str) or _first_number(version) != 1:
        raise ProtocolFault("bad_version")
    return Incoming(kind=cast(Literal["response", "error", "event", "ask"], kind), body=data)
