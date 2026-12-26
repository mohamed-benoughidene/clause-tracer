"""The composition root (S6-M4-T15)."""

import string
from datetime import timedelta
from pathlib import Path

import pytest

from clause_tracer.cli._wiring import (
    CancelFlag,
    SystemClock,
    build_cli_env,
    build_run_deps,
    new_record_id,
)
from clause_tracer.cli.runner import run_sent_review
from clause_tracer.cli.tests.steps_for_tests import (
    NOW,
    TEXT,
    CountingClient,
    RecordingSink,
    count_step,
    echo_step,
    make_row,
    never_cancelled,
)
from clause_tracer.core import (
    InMemoryReviewStore,
    RawKind,
    RawRecord,
    RecordId,
    ReviewId,
    ReviewStatus,
    Settings,
)

REVIEW = ReviewId("review-1")


def test_system_clock_is_utc() -> None:
    now = SystemClock().now()
    assert now.tzinfo is not None
    assert now.utcoffset() == timedelta(0)


def test_cancel_flag() -> None:
    flag = CancelFlag()
    assert flag() is False
    flag.set()
    assert flag() is True


def test_record_ids_are_new() -> None:
    first = new_record_id()
    second = new_record_id()
    assert first != second
    assert len(first) == 32
    assert set(first) <= set(string.hexdigits)


def test_built_deps_run_the_stand_in_step() -> None:
    store = InMemoryReviewStore()
    store.create_review(make_row("review-1"))
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-1"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.PASTED_TEXT,
            payload=TEXT,
            saved_at=NOW,
        )
    )
    store.set_status(REVIEW, ReviewStatus.RUNNING, NOW)
    settings = Settings(
        default_model="m1",
        step_models=(),
        private_mode_default=True,
        send_why_notes=False,
        auto_delete_days=30,
        data_dir="unused",
        log_level="info",
    )
    deps = build_run_deps(
        store=store,
        settings=settings,
        events=RecordingSink(),
        ai_client=CountingClient(),
    )
    result = run_sent_review(REVIEW, [count_step(), echo_step()], deps, never_cancelled)
    assert result.status is ReviewStatus.READY_TO_CHECK


def test_build_cli_env_holds_the_presidio_detector() -> None:
    from clause_tracer.adapters.presidio import IDENTITY

    env = build_cli_env()

    assert type(env.detector).__name__ == "PresidioDetector"
    assert env.detector_name == IDENTITY


def test_build_cli_env_registers_every_prompt_step() -> None:
    from clause_tracer.cli.pipeline import NoDetector, sent_steps
    from clause_tracer.core import CallInputs
    from clause_tracer.ingest import read_file

    env = build_cli_env()
    names = {
        name
        for step in sent_steps(source_name="", reader=read_file, detector=NoDetector())
        if step.prompt_hash is not None
        for name in (step.prompt_steps or (step.name,))
    }

    from clause_tracer.cli.pipeline import WRITING_STEPS

    names = names | set(WRITING_STEPS)
    assert names
    assert set(env.input_classes) == names
    assert all(env.input_classes[name] is CallInputs for name in names)


def test_build_cli_env_sets_the_live_client_factory() -> None:
    from clause_tracer.adapters.openrouter import check_key

    env = build_cli_env()

    assert env.ai_client is None
    assert env.make_ai_client is not None
    assert env.check_key is check_key


def test_the_live_client_reads_the_key_at_each_call_and_pauses_cancellably(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from clause_tracer.adapters import openrouter
    from clause_tracer.cli.engine import cancellable_sleep

    seen: dict[str, object] = {}

    class Recording(openrouter.OpenRouterClient):
        def __init__(self, **kwargs: object) -> None:
            seen.update(kwargs)
            super().__init__(**kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(openrouter, "OpenRouterClient", Recording)

    def key() -> str:
        return "sk-or-test-canary"

    client = build_cli_env().make_ai_client(key)  # type: ignore[misc]

    assert isinstance(client, Recording)
    assert seen["key"] is key
    assert seen["sleep"] is cancellable_sleep


def test_the_live_client_sends_through_its_transport(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx2

    from clause_tracer.adapters import openrouter
    from clause_tracer.adapters.openrouter.tests.samples import sample_request
    from clause_tracer.core import ModelServiceError

    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return httpx2.Response(401, content=b"{}")

    real = openrouter.OpenRouterClient

    def through_mock(**kwargs: object) -> openrouter.OpenRouterClient:
        return real(**{**kwargs, "transport": httpx2.MockTransport(handler)})  # type: ignore[arg-type]

    monkeypatch.setattr(openrouter, "OpenRouterClient", through_mock)
    factory = build_cli_env().make_ai_client
    assert factory is not None
    client = factory(lambda: "sk-or-test-canary")

    with pytest.raises(ModelServiceError):
        client.complete(sample_request("plain_open"))

    assert len(sent) == 1
    assert sent[0].headers["Authorization"] == "Bearer sk-or-test-canary"


def test_saved_replies_win_and_never_build_the_live_client(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import dataclasses

    from clause_tracer.adapters import openrouter
    from clause_tracer.cli.engine import _ai_client_for
    from clause_tracer.cli.serve.sample_replies import sample_recordings
    from clause_tracer.cli.serve.saved_replies import load_saved_replies, save_saved_replies

    def must_not_build(**kwargs: object) -> None:
        raise AssertionError("the live client was built while saved replies were given")

    monkeypatch.setattr(openrouter, "OpenRouterClient", must_not_build)
    path = tmp_path / "saved.json"
    save_saved_replies(sample_recordings(), path)
    env = dataclasses.replace(build_cli_env(), ai_client=load_saved_replies(path))

    assert _ai_client_for(env, None) is env.ai_client  # type: ignore[arg-type]
