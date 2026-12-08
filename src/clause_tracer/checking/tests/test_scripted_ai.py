"""Tests of the scripted AI client (S8-M2-T5)."""

import pytest

from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.core import AiClient, ModelServiceError
from clause_tracer.core.tests.shapes_for_tests import make_request


def test_replies_come_in_order_per_step() -> None:
    ai = ScriptedAi({"a": ["1", "2"], "b": ["x"]})
    assert ai.complete(make_request(step="a")).text == "1"
    assert ai.complete(make_request(step="b")).text == "x"
    assert ai.complete(make_request(step="a")).text == "2"


def test_error_class_is_raised_once() -> None:
    ai = ScriptedAi({"a": [ModelServiceError, "ok"]})
    with pytest.raises(ModelServiceError) as info:
        ai.complete(make_request(step="a"))
    assert dict(info.value.context) == {"step": "a"}
    assert ai.complete(make_request(step="a")).text == "ok"


def test_empty_queue_fails_loudly() -> None:
    ai = ScriptedAi({})
    with pytest.raises(AssertionError, match="no scripted reply for step a"):
        ai.complete(make_request(step="a"))


def test_unused_counts_what_was_never_asked() -> None:
    ai = ScriptedAi({"a": ["1", "2"], "b": ["x"]})
    ai.complete(make_request(step="a"))
    assert ai.unused() == {"a": 1, "b": 1}


def test_it_records_every_request() -> None:
    ai = ScriptedAi({"a": ["1", "2"]})
    first = make_request(step="a")
    second = make_request(step="a")
    ai.complete(first)
    ai.complete(second)
    assert ai.requests == [first, second]


def _takes_a_client(client: AiClient) -> None:
    assert client is not None


def test_it_fits_the_ai_client_protocol() -> None:
    _takes_a_client(ScriptedAi({}))
