"""The contract suite of the OpenRouter client (testing strategy 6.4, S9-M4-T6)."""

import json
from typing import Any

import pytest

from clause_tracer.adapters.openrouter.request import build_body
from clause_tracer.adapters.openrouter.tests.contract_run import (
    Outcome,
    load_cases,
    reply_summary,
    run_case,
    saved_request,
)
from clause_tracer.adapters.openrouter.tests.samples import sample_request
from clause_tracer.core import RateLimitedError

CASES = load_cases()


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_case(case: dict[str, Any]) -> None:
    outcome = run_case(case)
    assert outcome.requests == case["requests"]
    assert outcome.unused == 0
    assert outcome.sleeps == case.get("sleeps", [])
    expect = case["expect"]
    if "reply" in expect:
        assert outcome.error is None
        assert outcome.reply is not None
        assert reply_summary(outcome.reply) == expect["reply"]
        return
    assert outcome.reply is None
    assert outcome.error is not None
    assert outcome.error.code == expect["error"]
    if "retry_after_seconds" in expect:
        assert isinstance(outcome.error, RateLimitedError)
        assert outcome.error.retry_after_seconds == expect["retry_after_seconds"]


def test_the_saved_requests_are_what_the_builder_makes() -> None:
    for kind in ("cached_private", "plain_open"):
        assert build_body(sample_request(kind)) == saved_request(kind)


def test_every_saved_request_and_every_case_source_is_named() -> None:
    kinds = {case["request"] for case in CASES}
    assert kinds == {"cached_private", "plain_open"}
    assert {case["source"] for case in CASES} == {"built", "recorded"}
    assert len({case["id"] for case in CASES}) == len(CASES)


def test_every_reply_is_kept_exactly() -> None:
    case = next(item for item in CASES if item["id"] == "ok_cache_read")
    outcome: Outcome = run_case(case)
    assert outcome.reply is not None
    assert outcome.reply.raw_body == json.dumps(case["exchanges"][0]["body"]).encode()
