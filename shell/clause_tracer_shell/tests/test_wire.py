"""Tests for the shell's wire format: encode one line, parse one line."""

import json

import pytest

from clause_tracer.cli.serve import wire as engine_wire
from clause_tracer_shell.wire import (
    MAX_LINE_BYTES,
    PROTOCOL_VERSION,
    ProtocolFault,
    encode_request,
    parse_incoming,
)


def _line(**fields: object) -> bytes:
    message = {"protocol_version": "1.0.0", **fields}
    return json.dumps(message, separators=(",", ":")).encode("utf-8")


def test_request_line_is_sorted_ascii() -> None:
    line = encode_request("c1", "echo", {"text": "é"})

    assert "\\u00e9" in line.decode("utf-8")
    assert all(byte < 128 for byte in line)


def test_request_ends_with_newline() -> None:
    line = encode_request("c1", "echo", {})

    assert line.endswith(b"\n")
    assert line.count(b"\n") == 1


def test_long_request_raises() -> None:
    with pytest.raises(ValueError):
        encode_request("c1", "echo", {"text": "x" * 1_100_000})


def test_parse_response() -> None:
    incoming = parse_incoming(_line(type="response", id="c1", result={}))

    assert incoming.kind == "response"
    assert incoming.body["id"] == "c1"


@pytest.mark.parametrize(
    ("message", "kind"),
    [
        ({"type": "error", "id": "c1", "error": {"code": -32601, "context": {}}}, "error"),
        ({"type": "event", "event": "progress", "data": {}}, "event"),
        ({"type": "ask", "id": "a1", "ask": "passphrase", "body": {}}, "ask"),
    ],
)
def test_parse_each_kind(message: dict[str, object], kind: str) -> None:
    assert parse_incoming(_line(**message)).kind == kind


def test_not_json_is_a_fault() -> None:
    with pytest.raises(ProtocolFault) as raised:
        parse_incoming(b"not json")

    assert raised.value.reason == "not_json"


def test_unknown_type_is_a_fault() -> None:
    with pytest.raises(ProtocolFault) as raised:
        parse_incoming(_line(type="banana"))

    assert raised.value.reason == "bad_type"


def test_version_two_is_a_fault() -> None:
    line = json.dumps({"protocol_version": "2.0.0", "type": "response"}).encode("utf-8")

    with pytest.raises(ProtocolFault) as raised:
        parse_incoming(line)

    assert raised.value.reason == "bad_version"


def test_version_one_point_nine_is_accepted() -> None:
    line = json.dumps({"protocol_version": "1.9.0", "type": "response"}).encode("utf-8")

    assert parse_incoming(line).kind == "response"


def test_constants_equal_the_engine() -> None:
    assert PROTOCOL_VERSION == engine_wire.PROTOCOL_VERSION
    assert MAX_LINE_BYTES == engine_wire.MAX_LINE_BYTES
