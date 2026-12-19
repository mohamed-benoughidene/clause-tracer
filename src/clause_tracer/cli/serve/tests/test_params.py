"""Tests for reading request params (S12A-M3-T4)."""

import pytest

from clause_tracer.cli.serve.params import need_review_id, need_str, optional_int, optional_str
from clause_tracer.cli.serve.wire import FRAMING_BAD_PARAMS, Fault


def _fault(call: object) -> Fault:
    with pytest.raises(Fault) as raised:
        call()  # type: ignore[operator]
    assert raised.value.code == FRAMING_BAD_PARAMS
    return raised.value


def test_missing_field() -> None:
    fault = _fault(lambda: need_str({}, "review_id"))
    assert fault.context == {"field": "review_id"}


def test_wrong_type() -> None:
    fault = _fault(lambda: need_str({"review_id": 3}, "review_id"))
    assert fault.context == {"field": "review_id"}


def test_review_id_must_be_32_hex() -> None:
    for value in ("abc", "A" * 32, "g" * 32, "a" * 33):
        fault = _fault(lambda value=value: need_review_id({"review_id": value}))
        assert fault.context == {"field": "review_id"}


def test_optional_fields() -> None:
    assert optional_str({}, "tone") is None
    assert optional_str({"tone": None}, "tone") is None
    assert optional_str({"tone": "plain"}, "tone") == "plain"
    assert optional_int({}, "days") is None
    assert optional_int({"days": 3}, "days") == 3
    assert _fault(lambda: optional_str({"tone": 3}, "tone")).context == {"field": "tone"}
    assert _fault(lambda: optional_int({"days": "3"}, "days")).context == {"field": "days"}
