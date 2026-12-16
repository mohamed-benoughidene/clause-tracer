"""Reading a reply that has a gap (S9-M6-T2)."""

import json
from decimal import Decimal

from clause_tracer.adapters.openrouter.failures import Failure
from clause_tracer.adapters.openrouter.reply import read_answer
from clause_tracer.core import AiReply


def _read(
    usage: object, content: object = "{}", finish_reason: object = "stop"
) -> AiReply | Failure:
    body = {
        "id": "gen-1",
        "model": "m",
        "provider": "p",
        "choices": [{"finish_reason": finish_reason, "message": {"content": content}}],
        "usage": usage,
    }
    raw = json.dumps(body).encode()
    return read_answer(200, raw, retry_after_seconds=None, private=True, step="probe")


def _usage(cached: object) -> dict[str, object]:
    return {
        "prompt_tokens": 100,
        "completion_tokens": 10,
        "prompt_tokens_details": {"cached_tokens": cached},
        "cost": 0.003,
    }


def test_a_null_cached_tokens_counts_as_zero() -> None:
    reply = _read(_usage(None))
    assert isinstance(reply, AiReply)
    assert reply.usage.cached_input_tokens == 0


def test_a_cached_tokens_that_is_not_a_count_is_still_refused() -> None:
    assert isinstance(_read(_usage("7")), Failure)


def test_a_reply_that_cannot_be_used_keeps_its_reported_cost() -> None:
    failure = _read(_usage(0), content=None)
    assert isinstance(failure, Failure)
    assert failure.cost_usd == Decimal("0.003")


def test_a_reply_that_cannot_be_used_and_names_no_cost_has_none() -> None:
    failure = _read({}, content=None)
    assert isinstance(failure, Failure)
    assert failure.cost_usd is None


def test_null_content_with_length_is_a_cut_reply_with_empty_text() -> None:
    reply = _read(_usage(0), content=None, finish_reason="length")
    assert isinstance(reply, AiReply)
    assert reply.text == ""


def test_null_content_with_stop_is_still_a_failure() -> None:
    assert isinstance(_read(_usage(0), content=None, finish_reason="stop"), Failure)
