"""The error body of the engine protocol (S12A-M2-T2)."""

import json

from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.serve.errors import ReviewRunning, ServeRefusal, error_body
from clause_tracer.cli.serve.wire import FRAMING_NOT_JSON, Fault
from clause_tracer.core import (
    ClauseTracerError,
    ConfigError,
    ReviewId,
    ReviewNotFoundError,
)


def test_fault_keeps_its_number() -> None:
    body = error_body(Fault(FRAMING_NOT_JSON, {"reason": "x"}, request_id="r1"))
    assert body == {"code": FRAMING_NOT_JSON, "context": {"reason": "x"}}


def test_refusal_uses_its_key() -> None:
    body = error_body(CommandRefused("not_a_draft", {"id": "r", "status": "Ready"}))
    assert body == {
        "code": "not_a_draft",
        "context": {"review_id": "r", "status": "Ready"},
    }


def test_core_error_uses_its_code() -> None:
    body = error_body(ReviewNotFoundError({"review_id": "x"}))
    assert body == {"code": "review_not_found", "context": {"review_id": "x"}}


def test_review_running() -> None:
    body = error_body(ReviewRunning(ReviewId("r1")))
    assert body == {"code": "review_running", "context": {"review_id": "r1"}}


def test_serve_refusal_keeps_its_code_and_context() -> None:
    body = error_body(ServeRefusal("bad_fix", {"review_id": "r1"}))
    assert body == {"code": "bad_fix", "context": {"review_id": "r1"}}


def test_other_error_is_internal_with_no_context() -> None:
    body = error_body(KeyError("secret"))
    assert body == {"code": "internal", "context": {}}
    assert "secret" not in json.dumps(body)


def test_long_value_is_dropped() -> None:
    body = error_body(ConfigError({"setting": "a" * 201, "folder": "short"}))
    assert body["context"] == {"folder": "short"}


def test_object_value_is_dropped() -> None:
    body = error_body(ConfigError({"setting": ["not", "a", "text"]}))  # type: ignore[dict-item]
    assert body["context"] == {}


def test_bool_value_is_kept() -> None:
    body = error_body(ConfigError({"flag": True}))
    assert body["context"] == {"flag": True}


def _leaf_errors() -> list[type[ClauseTracerError]]:
    found: list[type[ClauseTracerError]] = []

    def walk(error_type: type[ClauseTracerError]) -> None:
        children = [
            child
            for child in error_type.__subclasses__()
            if child.__module__ == "clause_tracer.core.errors"
        ]
        if not children:
            found.append(error_type)
            return
        for child in children:
            walk(child)

    walk(ClauseTracerError)
    return found


def test_every_core_leaf_maps_to_its_own_code() -> None:
    for leaf in _leaf_errors():
        assert error_body(leaf())["code"] == leaf.code, leaf.__name__
