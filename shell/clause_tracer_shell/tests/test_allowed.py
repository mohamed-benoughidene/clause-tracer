"""Tests for the bridge allow-list: which engine methods a page may call."""

import pytest

from clause_tracer.cli.serve.methods import METHODS
from clause_tracer_shell.allowed import ALLOWED, BridgeRefusal, check_call


def _error(method: str, params: object) -> BridgeRefusal:
    with pytest.raises(BridgeRefusal) as raised:
        check_call(method, params)
    return raised.value


def test_unknown_method_refused() -> None:
    error = _error("delete_everything", {})

    assert error.code == "unknown_method"
    assert error.context == {"method": "delete_everything"}


def test_hello_is_not_allowed() -> None:
    assert _error("hello", {}).code == "unknown_method"


def test_missing_required_key() -> None:
    error = _error("get_review", {})

    assert error.code == "bad_params"
    assert error.context == {"field": "review_id"}


def test_extra_key_refused() -> None:
    error = _error("get_review", {"review_id": "r1", "extra": 1})

    assert error.code == "bad_params"
    assert error.context == {"field": "extra"}


def test_params_must_be_a_dict() -> None:
    error = _error("list_reviews", [1, 2])

    assert error.code == "bad_params"


@pytest.mark.parametrize("method", sorted(ALLOWED))
def test_every_method_accepts_its_full_key_set(method: str) -> None:
    required, optional = ALLOWED[method]
    check_call(method, {key: 0 for key in required | optional})


def test_allowed_methods_exist_in_the_engine() -> None:
    assert set(ALLOWED) == (set(METHODS) - {"hello"}) | {"cancel"}
