"""The lines of the engine protocol (S12A-M2-T1)."""

import json

import pytest

from clause_tracer.cli.serve.wire import (
    FRAMING_BAD_MESSAGE,
    FRAMING_BAD_PARAMS,
    FRAMING_NOT_JSON,
    FRAMING_VERSION,
    MAX_LINE_BYTES,
    PROTOCOL_VERSION,
    Answer,
    Fault,
    Request,
    encode_line,
    parse_line,
)


def _fault(line: bytes) -> Fault:
    with pytest.raises(Fault) as raised:
        parse_line(line)
    return raised.value


def _message(**fields: object) -> bytes:
    return json.dumps(fields, separators=(",", ":")).encode("utf-8")


def _request(**fields: object) -> bytes:
    base: dict[str, object] = {
        "protocol_version": PROTOCOL_VERSION,
        "type": "request",
        "id": "r1",
        "method": "hello",
    }
    return _message(**{**base, **fields})


def test_not_json() -> None:
    fault = _fault(b"{")
    assert fault.code == FRAMING_NOT_JSON
    assert fault.context == {}
    assert fault.request_id is None


def test_json_with_a_duplicate_key() -> None:
    fault = _fault(b'{"a":1,"a":2}')
    assert fault.code == FRAMING_NOT_JSON
    assert fault.context == {}
    assert fault.request_id is None


def test_deeply_nested_line_is_not_json() -> None:
    fault = _fault(b"[" * 100_000)
    assert fault.code == FRAMING_NOT_JSON
    assert fault.context == {}


def test_nan_is_not_json() -> None:
    fault = _fault(b'{"a":NaN}')
    assert fault.code == FRAMING_NOT_JSON
    assert fault.context == {}
    assert fault.request_id is None


def test_line_too_long() -> None:
    fault = _fault(b"x" * (MAX_LINE_BYTES + 1))
    assert fault.code == FRAMING_BAD_MESSAGE
    assert fault.context == {"reason": "line_too_long"}
    assert fault.request_id is None


def test_array_is_not_an_object() -> None:
    fault = _fault(b"[]")
    assert fault.code == FRAMING_BAD_MESSAGE
    assert fault.context == {"reason": "not_an_object"}
    assert fault.request_id is None


def test_missing_version() -> None:
    fault = _fault(b'{"type":"request","id":"r1","method":"hello"}')
    assert fault.code == FRAMING_BAD_MESSAGE
    assert fault.context == {"reason": "no_version"}
    assert fault.request_id is None


def test_version_not_three_numbers() -> None:
    fault = _fault(b'{"protocol_version":"1.0","type":"request","id":"r1","method":"hello"}')
    assert fault.code == FRAMING_BAD_MESSAGE
    assert fault.context == {"reason": "no_version"}


def test_other_type() -> None:
    fault = _fault(b'{"protocol_version":"1.0.0","type":"event","id":"r1"}')
    assert fault.code == FRAMING_BAD_MESSAGE
    assert fault.context == {"reason": "bad_type"}


def test_empty_id() -> None:
    fault = _fault(_request(id=""))
    assert fault.code == FRAMING_BAD_MESSAGE
    assert fault.context == {"reason": "bad_id"}


def test_long_id() -> None:
    fault = _fault(_request(id="x" * 65))
    assert fault.code == FRAMING_BAD_MESSAGE
    assert fault.context == {"reason": "bad_id"}


def test_method_not_a_string() -> None:
    fault = _fault(_request(method=5))
    assert fault.code == FRAMING_BAD_MESSAGE
    assert fault.context == {"reason": "bad_method"}
    assert fault.request_id == "r1"


def test_params_not_an_object() -> None:
    fault = _fault(_request(params=[]))
    assert fault.code == FRAMING_BAD_PARAMS
    assert fault.context == {}
    assert fault.request_id == "r1"


def test_answer_without_result() -> None:
    fault = _fault(_message(protocol_version=PROTOCOL_VERSION, type="answer", id="a1"))
    assert fault.code == FRAMING_BAD_MESSAGE
    assert fault.context == {"reason": "bad_result"}
    assert fault.request_id == "a1"


def test_other_first_number() -> None:
    fault = _fault(_request(protocol_version="2.0.0"))
    assert fault.code == FRAMING_VERSION
    assert fault.context == {"engine": PROTOCOL_VERSION, "window": "2.0.0"}
    assert fault.request_id == "r1"


def test_request_parses() -> None:
    parsed = parse_line(
        b'{"protocol_version":"1.0.0","type":"request","id":"r1","method":"hello","params":{"a":1}}'
    )
    assert parsed == Request(id="r1", method="hello", params={"a": 1})


def test_missing_params_is_empty() -> None:
    parsed = parse_line(_request())
    assert isinstance(parsed, Request)
    assert parsed.params == {}


def test_answer_parses() -> None:
    parsed = parse_line(
        b'{"protocol_version":"1.0.0","type":"answer","id":"a1","result":{"passphrase":"x"}}'
    )
    assert parsed == Answer(id="a1", result={"passphrase": "x"})


def test_other_second_and_third_numbers_pass() -> None:
    parsed = parse_line(_request(protocol_version="1.7.3"))
    assert isinstance(parsed, Request)


def test_encode_is_sorted_and_ascii() -> None:
    assert encode_line({"b": "é", "a": 1}) == (
        b'{"a":1,"b":"\\u00e9","protocol_version":"1.0.0"}\n'
    )


def test_encode_keeps_a_given_version() -> None:
    line = encode_line({"protocol_version": "1.5.0", "type": "response"})
    assert json.loads(line)["protocol_version"] == "1.5.0"


def test_encode_refuses_nan() -> None:
    with pytest.raises(ValueError):
        encode_line({"x": float("nan")})


def test_encode_refuses_a_long_message() -> None:
    with pytest.raises(ValueError, match="message too long"):
        encode_line({"x": "a" * MAX_LINE_BYTES})
