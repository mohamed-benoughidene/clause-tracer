"""The tools that never send start without a live AI client (S12D-M2-T3).

A counting factory stands in for the live one. A tool that builds its env with
`build_tool_env` never calls it, so the count stays 0 even for a review with stale steps.
"""

import dataclasses
import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest

from clause_tracer.cli import (
    _wiring,
    cache_report,
    commands,
    labels,
    paid_rewrite,
    replay,
    set_fixtures,
    set_run,
)
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.pipeline import sent_steps as real_sent_steps
from clause_tracer.cli.tests.sample_review_for_tests import run_sample
from clause_tracer.core import AiClient


class _Counter:
    """Counts the builds of the AI client; a call of the client would fail the test."""

    def __init__(self) -> None:
        self.built = 0

    def __call__(self, key: Callable[[], str]) -> AiClient:
        self.built += 1
        return cast(AiClient, _NoCall())


class _NoCall:
    def complete(self, request: Any) -> Any:
        raise AssertionError("an AI call was made by a tool that never sends")


def _wired(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[_Counter, str]:
    """The review with stale steps, and a build_cli_env that holds the counting factory."""
    env, review_id = run_sample(tmp_path)
    counter = _Counter()
    wired = dataclasses.replace(env, ai_client=None, make_ai_client=counter)

    def changed(*args: Any, **kwargs: Any) -> tuple[Any, ...]:
        new_hash = hashlib.sha256(b"a changed step version").hexdigest()
        steps = real_sent_steps(*args, **kwargs)
        return tuple(
            dataclasses.replace(step, prompt_hash=new_hash) if step.prompt_hash else step
            for step in steps
        )

    monkeypatch.setattr(commands, "sent_steps", changed)
    # Every tool and the module of `_wiring` get the wired env in place of the real one, so no
    # test ever opens the person's real key store or data folder.
    monkeypatch.setattr(_wiring, "build_cli_env", lambda: wired)
    for module in (labels, cache_report, set_fixtures, replay, paid_rewrite, set_run):
        # A tool before the change had its own name for the real env; now it has none.
        monkeypatch.setattr(module, "build_cli_env", lambda: wired, raising=False)
    return counter, str(review_id)


def test_the_control_counts_a_build_of_the_wired_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    counter, _review = _wired(tmp_path, monkeypatch)
    with open_engine(_wiring.build_cli_env()):
        pass
    assert counter.built == 1


def test_build_tool_env_has_no_live_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _wired(tmp_path, monkeypatch)
    tool_env = _wiring.build_tool_env()
    assert tool_env.make_ai_client is None


@pytest.mark.parametrize(
    "tool,argv_of",
    [
        (labels, lambda review: ["--clean", review, "--planted", review]),
        (cache_report, lambda review: ["--review", review]),
        (set_fixtures, lambda review: ["--review", review, "--count-only"]),
        (replay, lambda review: ["--review", review]),
    ],
)
def test_a_tool_that_never_sends_builds_no_client_on_stale_steps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tool: Any, argv_of: Any
) -> None:
    counter, review = _wired(tmp_path, monkeypatch)

    tool.main(argv_of(review))

    assert counter.built == 0


def test_the_paid_tools_start_from_the_tool_env(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Started(Exception):
        pass

    def spy(calls: list[str], name: str) -> Any:
        def started() -> None:
            calls.append(name)
            raise _Started

        return started

    for module, name in ((paid_rewrite, "paid_rewrite"), (set_run, "set_run")):
        calls: list[str] = []
        monkeypatch.setattr(module, "build_tool_env", spy(calls, name))
        with pytest.raises(_Started):
            if module is paid_rewrite:
                paid_rewrite.main(["--run-limit", "0.25", "--review", "x" * 32, "rewrite"])
            else:
                set_run.main(["--folder", str(Path.cwd()), "--run-limit", "0.25", "--run", "r"])
        assert calls == [name]
