"""The cost so far of a review (S1-M5-T10, system design 7, Spec 9)."""

import dataclasses
from datetime import UTC, datetime
from decimal import Decimal

from clause_tracer.core import AiRecord, CostTotal, Usage, total_cost
from clause_tracer.core.tests.shapes_for_tests import make_record, make_reply

NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC)


def _record_with_cost(record_id: str, cost: Decimal | None) -> AiRecord:
    return dataclasses.replace(
        make_record(record_id, "review-1", NOW),
        reply=dataclasses.replace(
            make_reply(),
            usage=Usage(
                input_tokens=10,
                cached_input_tokens=0,
                output_tokens=5,
                cost_usd=cost,
            ),
        ),
    )


def test_total_of_no_records_is_complete_zero() -> None:
    assert total_cost(()) == CostTotal(known_usd=Decimal("0"), unpriced_calls=0)


def test_total_sums_known_prices() -> None:
    total = total_cost(
        (
            _record_with_cost("rec-1", Decimal("0.0012")),
            _record_with_cost("rec-2", Decimal("0.0030")),
        )
    )
    assert total.known_usd == Decimal("0.0042")
    assert total.unpriced_calls == 0


def test_call_without_price_is_counted() -> None:
    total = total_cost(
        (
            _record_with_cost("rec-1", Decimal("0.0012")),
            _record_with_cost("rec-2", None),
        )
    )
    assert total.known_usd == Decimal("0.0012")
    assert total.unpriced_calls == 1


def test_failed_call_is_counted_as_unpriced() -> None:
    failed = dataclasses.replace(
        make_record("rec-1", "review-1", NOW),
        reply=None,
        error_code="model_timeout",
    )
    total = total_cost((failed,))
    assert total.known_usd == Decimal("0")
    assert total.unpriced_calls == 1
