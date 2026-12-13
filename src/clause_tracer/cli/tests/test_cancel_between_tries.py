"""Ctrl+C stops the tries of one AI call (S9-M5-T9)."""

import time

import httpx2
import pytest

from clause_tracer.adapters.openrouter import OpenRouterClient
from clause_tracer.cli.engine import cancellable_sleep, ctrl_c_cancels
from clause_tracer.cli.runner import run_steps
from clause_tracer.cli.tests.steps_for_tests import echo_step, make_deps
from clause_tracer.cli.tests.test_runner_ai import REVIEW, _store
from clause_tracer.core import ReviewCancelled


class Switch:
    def __init__(self) -> None:
        self.on = False

    def set(self) -> None:
        self.on = True

    def __call__(self) -> bool:
        return self.on


def _record_naps(
    monkeypatch: pytest.MonkeyPatch, *, cancel_after: int, flag: Switch
) -> list[float]:
    naps: list[float] = []

    def nap(seconds: float) -> None:
        naps.append(seconds)
        if len(naps) == cancel_after:
            flag.set()

    monkeypatch.setattr(time, "sleep", nap)
    return naps


def test_a_pause_with_no_run_sleeps_the_whole_time(monkeypatch: pytest.MonkeyPatch) -> None:
    naps = _record_naps(monkeypatch, cancel_after=0, flag=Switch())
    cancellable_sleep(0.25)
    assert sum(naps) == pytest.approx(0.25)
    assert max(naps) <= 0.1


def test_a_cancel_during_a_pause_ends_it(monkeypatch: pytest.MonkeyPatch) -> None:
    flag = Switch()
    naps = _record_naps(monkeypatch, cancel_after=2, flag=flag)
    with ctrl_c_cancels(flag, enabled=False), pytest.raises(ReviewCancelled):
        cancellable_sleep(60.0)
    assert len(naps) == 2


def test_the_cancel_of_a_run_ends_with_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    flag = Switch()
    flag.set()
    naps = _record_naps(monkeypatch, cancel_after=0, flag=flag)
    with ctrl_c_cancels(flag, enabled=False):
        pass
    cancellable_sleep(0.1)
    assert naps == [pytest.approx(0.1)]


@pytest.mark.parametrize("failing", ["timeout", "busy"])
def test_no_new_try_is_sent_after_a_cancel(failing: str) -> None:
    flag = Switch()
    sent: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        flag.set()
        if failing == "timeout":
            raise httpx2.ReadTimeout("slow", request=request)
        return httpx2.Response(429, headers={"Retry-After": "60"}, json={"error": {"code": 429}})

    client = OpenRouterClient(
        key=lambda: "sk-or-v1-test",
        transport=httpx2.MockTransport(handle),
        sleep=cancellable_sleep,
    )
    store = _store()
    with ctrl_c_cancels(flag, enabled=False), pytest.raises(ReviewCancelled) as caught:
        run_steps(REVIEW, [echo_step()], make_deps(store, ai_client=client), flag)
    client.close()
    assert len(sent) == 1
    assert caught.value.__context__ is None
    assert store.load_records(REVIEW) == ()
