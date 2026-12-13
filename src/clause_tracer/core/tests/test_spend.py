"""The rules of the spend guard (S9-M6-T1)."""

from decimal import Decimal

import pytest

from clause_tracer.core import (
    FAILED_CALL_FLOOR_USD,
    TOTAL_LIMIT_USD,
    PromptMessage,
    SpendLimits,
    cache_key,
    failed_call_cost,
    limit_reached,
)

LIMITS = SpendLimits(run_usd=Decimal("0.25"), total_usd=Decimal("4.75"))


def test_the_budget_is_the_owners_figure() -> None:
    assert Decimal("4.75") == TOTAL_LIMIT_USD
    assert Decimal("0.01") == FAILED_CALL_FLOOR_USD


def test_a_limit_must_be_more_than_zero() -> None:
    with pytest.raises(ValueError):
        SpendLimits(run_usd=Decimal("0"), total_usd=Decimal("1"))


def test_a_failed_call_counts_as_the_dearest_reply_and_one_cent_at_least() -> None:
    assert failed_call_cost(Decimal("0")) == Decimal("0.01")
    assert failed_call_cost(Decimal("0.004")) == Decimal("0.01")
    assert failed_call_cost(Decimal("0.03")) == Decimal("0.03")


def test_no_limit_is_reached_below_both() -> None:
    assert limit_reached(Decimal("0.24"), Decimal("1"), LIMITS) is None


def test_the_run_limit_stops_at_equal() -> None:
    assert limit_reached(Decimal("0.25"), Decimal("1"), LIMITS) == "run"


def test_the_total_limit_wins_when_both_are_reached() -> None:
    assert limit_reached(Decimal("0.30"), Decimal("4.75"), LIMITS) == "total"


def test_a_cache_key_is_the_first_part_of_two_of_one_role() -> None:
    messages = (
        PromptMessage(role="system", text="rules"),
        PromptMessage(role="user", text="contract"),
        PromptMessage(role="user", text="task"),
    )
    assert cache_key(messages) == "contract"


def test_a_call_with_no_two_parts_of_one_role_asks_for_no_cache() -> None:
    messages = (PromptMessage(role="system", text="a"), PromptMessage(role="user", text="b"))
    assert cache_key(messages) is None
