"""The events of serve mode, with no money (S12A-M2-T3)."""

from decimal import Decimal

from clause_tracer.cli.events import (
    MONEY_FIELDS,
    CallFinished,
    ReviewFailed,
    ReviewInterrupted,
    ReviewReady,
    StepFinished,
    StepStarted,
    event_json,
)
from clause_tracer.cli.serve.events_out import has_money_key, serve_event
from clause_tracer.core import ReviewId


def test_step_started() -> None:
    result = serve_event(StepStarted(review_id=ReviewId("r1"), step="split", index=1, total=3))
    assert result == {
        "type": "event",
        "event": "step_started",
        "review_id": "r1",
        "step": "split",
        "index": 1,
        "total": 3,
    }


def test_call_finished_has_tokens_and_no_money() -> None:
    result = serve_event(
        CallFinished(
            review_id=ReviewId("r1"),
            step="judge",
            attempt=1,
            cost_usd=Decimal("0.01"),
            input_tokens=10,
            cached_input_tokens=2,
            output_tokens=5,
        )
    )
    assert result["input_tokens"] == 10
    assert result["cached_input_tokens"] == 2
    assert result["output_tokens"] == 5
    assert result["attempt"] == 1
    assert "cost_usd" not in result


def test_interrupted_has_no_money() -> None:
    result = serve_event(
        ReviewInterrupted(
            review_id=ReviewId("r1"),
            code="network_unavailable",
            step="judge",
            index=2,
            known_usd=Decimal("0.02"),
            unpriced_calls=1,
        )
    )
    assert result["code"] == "network_unavailable"
    assert result["step"] == "judge"
    assert result["index"] == 2
    assert "known_usd" not in result
    assert "unpriced_calls" not in result


def test_failed_has_no_money() -> None:
    result = serve_event(
        ReviewFailed(
            review_id=ReviewId("r1"),
            code="model_timeout",
            step=None,
            index=None,
            known_usd=Decimal("0.03"),
            unpriced_calls=2,
        )
    )
    assert result["code"] == "model_timeout"
    assert "known_usd" not in result
    assert "unpriced_calls" not in result


def test_step_finished() -> None:
    result = serve_event(
        StepFinished(review_id=ReviewId("r1"), step="split", index=1, total=3, from_store=True)
    )
    assert result == {
        "type": "event",
        "event": "step_finished",
        "review_id": "r1",
        "step": "split",
        "index": 1,
        "total": 3,
        "from_store": True,
    }


def test_review_ready_in_serve_has_the_type_and_name() -> None:
    result = serve_event(ReviewReady(review_id=ReviewId("r1")))
    assert result == {"type": "event", "event": "review_ready", "review_id": "r1"}


def test_money_check_finds_a_nested_key() -> None:
    assert has_money_key({"a": [{"cost_usd": 1}]})


def test_money_check_passes_a_clean_event() -> None:
    assert not has_money_key({"a": [1, "b"], "known": {"x": False}})


def test_money_keys_are_the_three_names() -> None:
    assert frozenset({"cost_usd", "known_usd", "unpriced_calls"}) == MONEY_FIELDS


def test_the_cli_event_line_still_has_money() -> None:
    line = event_json(
        CallFinished(
            review_id=ReviewId("r1"),
            step="judge",
            attempt=1,
            cost_usd=Decimal("0.01"),
            input_tokens=10,
            cached_input_tokens=2,
            output_tokens=5,
        )
    )
    assert "cost_usd" in line
