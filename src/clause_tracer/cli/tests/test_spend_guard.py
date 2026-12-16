"""The spend guard and its running-total file (S9-M6-T2)."""

import dataclasses
import json
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import httpx2
import pytest

from clause_tracer.adapters.openrouter import OpenRouterClient
from clause_tracer.adapters.openrouter.tests.samples import sample_request
from clause_tracer.cli.runner import RETRY_MAX_TOKENS
from clause_tracer.cli.spend_guard import SpendGuard, SpendLedger
from clause_tracer.core import (
    AiClient,
    AiReply,
    AiRequest,
    ClauseId,
    ModelReplyInvalidError,
    NetworkUnavailableError,
    NoCostReportedError,
    PrivacyMode,
    PromptMessage,
    SpendLedgerError,
    SpendLimitReachedError,
    SpendLimits,
    Usage,
)
from clause_tracer.core.tests.shapes_for_tests import EchoInputs

LIMITS = SpendLimits(run_usd=Decimal("0.05"), total_usd=Decimal("0.10"))


class ScriptedClient:
    """Each outcome is one try: a cost, None for a reply with no cost, or an error."""

    def __init__(self, hook: Callable[[], None], *outcomes: Decimal | None | Exception) -> None:
        self._hook = hook
        self._outcomes = list(outcomes)
        self.tries = 0

    def complete(self, request: AiRequest) -> AiReply:
        self._hook()
        self.tries += 1
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return AiReply(
            raw_body=b"{}",
            text="{}",
            model_used="m",
            provider_used="p",
            usage=Usage(input_tokens=1, cached_input_tokens=0, output_tokens=1, cost_usd=outcome),
            generation_id="g",
        )


def _request() -> AiRequest:
    return AiRequest(
        step="probe",
        prompt_id="probe",
        prompt_version=1,
        inputs=EchoInputs(clause_id=ClauseId("1"), text="x"),
        messages=(PromptMessage(role="user", text="x"),),
        schema_id="probe",
        json_schema={"type": "object"},
        model="m1",
        privacy_mode=PrivacyMode.ON,
        max_tokens=64,
    )


def _guard(
    tmp_path: Path, *outcomes: Decimal | None | Exception
) -> tuple[SpendGuard, SpendLedger, list[ScriptedClient]]:
    ledger = SpendLedger(tmp_path / "spend.json")
    made: list[ScriptedClient] = []

    def make(hook: Callable[[], None], on_cost: Callable[[Decimal], None]) -> AiClient:
        made.append(ScriptedClient(hook, *outcomes))
        return made[0]

    return SpendGuard(make, ledger, LIMITS), ledger, made


def test_a_missing_file_is_a_total_of_zero(tmp_path: Path) -> None:
    assert SpendLedger(tmp_path / "none.json").total() == Decimal("0")


def test_the_total_is_kept_between_ledgers(tmp_path: Path) -> None:
    SpendLedger(tmp_path / "a" / "s.json").add(Decimal("0.02"))
    assert SpendLedger(tmp_path / "a" / "s.json").total() == Decimal("0.02")


@pytest.mark.parametrize("text", ["not json", '{"total_usd": "x"}', '{"total_usd": "-1"}', "[]"])
def test_a_bad_file_is_refused(tmp_path: Path, text: str) -> None:
    path = tmp_path / "s.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SpendLedgerError):
        SpendLedger(path).total()


def test_a_priced_reply_replaces_its_hold(tmp_path: Path) -> None:
    guard, ledger, _ = _guard(tmp_path, Decimal("0.003"))
    guard.complete(_request())
    assert guard.run_spent == Decimal("0.003")
    assert ledger.total() == Decimal("0.003")


def test_the_hold_is_written_before_the_try_is_made(tmp_path: Path) -> None:
    seen: list[Decimal] = []
    ledger = SpendLedger(tmp_path / "spend.json")

    class Watching:
        def __init__(self, hook: Callable[[], None], on_cost: Callable[[Decimal], None]) -> None:
            self._hook = hook

        def complete(self, request: AiRequest) -> AiReply:
            self._hook()
            seen.append(ledger.total())
            raise NetworkUnavailableError()

    guard = SpendGuard(Watching, ledger, LIMITS)
    with pytest.raises(NetworkUnavailableError):
        guard.complete(_request())
    assert seen == [Decimal("0.01")]


def test_the_run_limit_stops_the_next_call_and_the_try_is_not_made(tmp_path: Path) -> None:
    guard, _, made = _guard(tmp_path, Decimal("0.05"), Decimal("0.01"))
    guard.complete(_request())
    with pytest.raises(SpendLimitReachedError) as raised:
        guard.complete(_request())
    assert raised.value.context["reason"] == "run"
    assert made[0].tries == 1


def test_the_total_limit_counts_earlier_runs(tmp_path: Path) -> None:
    guard, ledger, made = _guard(tmp_path, Decimal("0.01"))
    ledger.add(Decimal("0.10"))
    with pytest.raises(SpendLimitReachedError) as raised:
        guard.complete(_request())
    assert raised.value.context["reason"] == "total"
    assert made[0].tries == 0


def test_a_reply_with_no_cost_stops_the_run_and_keeps_its_hold(tmp_path: Path) -> None:
    guard, ledger, _ = _guard(tmp_path, None)
    with pytest.raises(NoCostReportedError):
        guard.complete(_request())
    assert ledger.total() == Decimal("0.01")


def test_a_failed_try_counts_as_the_dearest_reply_so_far(tmp_path: Path) -> None:
    guard, ledger, _ = _guard(tmp_path, Decimal("0.02"), NetworkUnavailableError())
    guard.complete(_request())
    with pytest.raises(NetworkUnavailableError):
        guard.complete(_request())
    assert ledger.total() == Decimal("0.04")


def test_a_failed_first_try_counts_one_cent(tmp_path: Path) -> None:
    guard, ledger, _ = _guard(tmp_path, NetworkUnavailableError())
    with pytest.raises(NetworkUnavailableError):
        guard.complete(_request())
    assert ledger.total() == Decimal("0.01")


def _two_part_request() -> AiRequest:
    return dataclasses.replace(
        _request(),
        messages=(
            PromptMessage(role="user", text="contract"),
            PromptMessage(role="user", text="task"),
        ),
    )


def test_a_repeated_cache_part_with_no_cached_tokens_is_a_miss(tmp_path: Path) -> None:
    guard, _, _ = _guard(tmp_path, Decimal("0.01"), Decimal("0.01"))
    guard.complete(_two_part_request())
    assert guard.cache_misses == 0
    guard.complete(_two_part_request())
    assert guard.cache_misses == 1


def test_a_call_with_no_cache_part_is_never_a_miss(tmp_path: Path) -> None:
    guard, _, _ = _guard(tmp_path, Decimal("0.01"), Decimal("0.01"))
    guard.complete(_request())
    guard.complete(_request())
    assert guard.cache_misses == 0


def _reply_body(cost: float) -> dict[str, object]:
    return {
        "id": "gen-0000000001-Aa1Bb2Cc3Dd4",
        "object": "chat.completion",
        "model": "anthropic/claude-haiku-5.5",
        "provider": "Google",
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {
                    "role": "assistant",
                    "content": '{"clause_ids":["c1","c2"],"note":["x"]}',
                },
            }
        ],
        "usage": {
            "prompt_tokens": 100,
            "completion_tokens": 10,
            "total_tokens": 110,
            "prompt_tokens_details": {"cached_tokens": 0},
            "cost": cost,
        },
    }


def test_a_timeout_that_is_tried_again_counts_both_tries(tmp_path: Path) -> None:
    answers: list[httpx2.Response | Exception] = [
        httpx2.ReadTimeout("slow"),
        httpx2.Response(200, content=json.dumps(_reply_body(0.003)).encode()),
    ]

    def handler(request: httpx2.Request) -> httpx2.Response:
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    ledger = SpendLedger(tmp_path / "spend.json")
    guard = SpendGuard(
        lambda hook, on_cost: OpenRouterClient(
            key=lambda: "sk-or-canary",
            transport=httpx2.MockTransport(handler),
            sleep=lambda _seconds: None,
            before_attempt=hook,
            on_failed_cost=on_cost,
        ),
        ledger,
        LIMITS,
    )
    reply = guard.complete(sample_request("plain_open"))
    assert reply.usage.cost_usd == Decimal("0.003")
    assert ledger.total() == Decimal("0.013")


def test_the_retries_stop_at_the_limit(tmp_path: Path) -> None:
    sent: list[int] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(1)
        raise httpx2.ReadTimeout("slow")

    ledger = SpendLedger(tmp_path / "spend.json")
    guard = SpendGuard(
        lambda hook, on_cost: OpenRouterClient(
            key=lambda: "sk-or-canary",
            transport=httpx2.MockTransport(handler),
            sleep=lambda _seconds: None,
            before_attempt=hook,
            on_failed_cost=on_cost,
        ),
        ledger,
        SpendLimits(run_usd=Decimal("0.02"), total_usd=Decimal("4.75")),
    )
    with pytest.raises(SpendLimitReachedError):
        guard.complete(sample_request("plain_open"))
    assert len(sent) == 2
    assert ledger.total() == Decimal("0.02")


def _real_guard(tmp_path: Path, body: dict[str, object]) -> tuple[SpendGuard, SpendLedger]:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, content=json.dumps(body).encode())

    ledger = SpendLedger(tmp_path / "spend.json")
    guard = SpendGuard(
        lambda hook, on_cost: OpenRouterClient(
            key=lambda: "sk-or-canary",
            transport=httpx2.MockTransport(handler),
            sleep=lambda _seconds: None,
            before_attempt=hook,
            on_failed_cost=on_cost,
        ),
        ledger,
        LIMITS,
    )
    return guard, ledger


def test_a_reply_the_app_cannot_use_counts_its_reported_cost(tmp_path: Path) -> None:
    body = _reply_body(0.03)
    body["choices"] = [{"index": 0, "message": {"role": "assistant", "content": None}}]
    guard, ledger = _real_guard(tmp_path, body)
    with pytest.raises(ModelReplyInvalidError):
        guard.complete(sample_request("plain_open"))
    assert guard.run_spent == Decimal("0.03")
    assert ledger.total() == Decimal("0.03")


def test_a_reply_the_app_cannot_use_with_no_cost_keeps_its_hold(tmp_path: Path) -> None:
    body = _reply_body(0.03)
    body["choices"] = []
    del body["usage"]
    guard, ledger = _real_guard(tmp_path, body)
    with pytest.raises(ModelReplyInvalidError):
        guard.complete(sample_request("plain_open"))
    assert ledger.total() == Decimal("0.01")


def test_retry_that_reads_no_cache_is_counted_as_a_miss(tmp_path: Path) -> None:
    guard, _, _ = _guard(tmp_path, Decimal("0.01"), Decimal("0.01"))
    request = _two_part_request()
    guard.complete(request)
    assert guard.cache_misses == 0
    guard.complete(dataclasses.replace(request, max_tokens=RETRY_MAX_TOKENS))
    assert guard.cache_misses == 1
