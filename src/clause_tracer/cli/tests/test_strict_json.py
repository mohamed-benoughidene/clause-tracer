"""The strict JSON gate (S6-M4-T4)."""

import pytest

from clause_tracer.cli.strict_json import StrictJsonError, load_strict_json


def _reason(data: bytes) -> str:
    with pytest.raises(StrictJsonError) as raised:
        load_strict_json(data)
    return raised.value.reason


def test_reads_plain_json() -> None:
    assert load_strict_json(b'{"a":[1,1.5,"x",true,null]}') == {"a": [1, 1.5, "x", True, None]}


def test_duplicate_key_is_refused() -> None:
    assert _reason(b'{"a":1,"a":2}') == "duplicate_key"


def test_nested_duplicate_key_is_refused() -> None:
    assert _reason(b'{"a":{"b":1,"b":1}}') == "duplicate_key"


def test_not_finite_is_refused() -> None:
    for data in (b"NaN", b'{"a":Infinity}', b"[-Infinity]", b"[1e999]"):
        assert _reason(data) == "not_finite"


def test_deep_nesting_is_refused() -> None:
    assert _reason(b"[" * 200_000) == "too_deep"


def test_bad_utf8_is_refused() -> None:
    assert _reason(b'{"a":"\xff"}') == "not_utf8"


def test_byte_order_mark_is_refused() -> None:
    assert _reason(b"\xef\xbb\xbf{}") == "not_json"


def test_not_json_is_refused() -> None:
    assert _reason(b"{") == "not_json"


def test_very_long_number_is_refused() -> None:
    assert _reason(b'{"a":' + b"9" * 5000 + b"}") == "number_too_long"


def test_lone_surrogate_is_refused() -> None:
    for data in (b'"\\ud800"', b'{"a":["x","\\udfff"]}', b'{"\\ud800":1}'):
        assert _reason(data) == "lone_surrogate"


def test_surrogate_pair_is_read() -> None:
    assert load_strict_json(b'"\\ud83d\\ude00"') == "\U0001f600"


def test_error_holds_no_data() -> None:
    with pytest.raises(StrictJsonError) as raised:
        load_strict_json(b'{"Kestrel7Canary":1,"Kestrel7Canary":2}')
    assert str(raised.value) == "duplicate_key"
