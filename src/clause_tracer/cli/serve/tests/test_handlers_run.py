"""Tests for the run handlers (S12A-M3-T8)."""

import dataclasses
import io
import json
import shutil
import threading
import time
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import cast

import pytest

from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.errors import ReviewRunning
from clause_tracer.cli.serve.events_out import has_money_key
from clause_tracer.cli.serve.handlers_data import set_settings
from clause_tracer.cli.serve.handlers_draft import create_draft, update_draft
from clause_tracer.cli.serve.handlers_run import (
    rerun_review,
    resume_review,
    set_private_mode,
    start_review,
)
from clause_tracer.cli.serve.sample_replies import sample_recordings
from clause_tracer.cli.serve.session import Context, Session
from clause_tracer.cli.steps import StepSpec
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT, run_sample
from clause_tracer.cli.tests.steps_for_tests import NOW
from clause_tracer.cli.tests.test_rerun import (
    RerunClient,
    _change_limit,
    _reviewed,
    _save_suggestion,
)
from clause_tracer.core import (
    AiReply,
    AiRequest,
    CheckDecision,
    Level,
    NetworkUnavailableError,
    PositionCheck,
    PositionId,
    PrivacyMode,
    ReplayAiClient,
    ReviewId,
    ReviewStatus,
    SuggestionLevel,
    SuggestionState,
    Wording,
    WrittenBy,
)


class _BlockingClient:
    """A replay client that waits on an event at its first call."""

    def __init__(self, inner: ReplayAiClient | RerunClient) -> None:
        self._inner = inner
        self.reached = threading.Event()
        self.release = threading.Event()

    def complete(self, request: AiRequest) -> AiReply:
        self.reached.set()
        assert self.release.wait(10)
        return self._inner.complete(request)


@contextmanager
def _context_of(env: CliEnv, out: io.BytesIO) -> Iterator[Context]:
    with open_engine(env) as engine:
        channel = Channel(out)
        session = Session(env=env, channel=channel, methods={})
        session.engine = engine
        yield Context(engine=engine, env=env, channel=channel, session=session)


@contextmanager
def _context_for(env: CliEnv) -> Iterator[Context]:
    with _context_of(env, io.BytesIO()) as context:
        yield context


@contextmanager
def _context(tmp_path: Path) -> Iterator[Context]:
    with _context_for(make_env(tmp_path)) as context:
        yield context


def _wait_for_the_run(session: Session) -> None:
    for _ in range(2000):
        if session.run_thread is None:
            return
        time.sleep(0.005)
    raise AssertionError("the run did not finish")


def _file(tmp_path: Path) -> Path:
    path = tmp_path / "contract.txt"
    shutil.copyfile(SAMPLE_CONTRACT, path)
    return path


def _confirmed_draft(context: Context, tmp_path: Path) -> str:
    review_id = uuid.uuid4().hex
    create_draft(
        context,
        {
            "review_id": review_id,
            "path": str(_file(tmp_path)),
            "parties": [{"name": "Zebulon Quillfeather", "address": None, "yours": True}],
        },
    )
    update_draft(context, {"review_id": review_id, "confirm": True})
    return review_id


def test_start_with_the_live_client_and_no_saved_key_is_no_key_and_no_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import dataclasses

    import httpx2

    from clause_tracer.adapters import openrouter
    from clause_tracer.cli._wiring import live_ai_client

    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return httpx2.Response(200, content=b"{}")

    real = openrouter.OpenRouterClient

    def through_mock(**kwargs: object) -> openrouter.OpenRouterClient:
        return real(**{**kwargs, "transport": httpx2.MockTransport(handler)})  # type: ignore[arg-type]

    monkeypatch.setattr(openrouter, "OpenRouterClient", through_mock)
    env = dataclasses.replace(make_env(tmp_path), make_ai_client=live_ai_client)
    with _context_for(env) as context:
        review_id = _confirmed_draft(context, tmp_path)
        with pytest.raises(CommandRefused) as raised:
            start_review(context, {"review_id": review_id})

    assert raised.value.key == "no_key"
    assert sent == []


def test_start_with_no_client_is_no_key(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        review_id = _confirmed_draft(context, tmp_path)
        with pytest.raises(CommandRefused) as raised:
            start_review(context, {"review_id": review_id})

    assert raised.value.key == "no_key"


def test_start_of_a_review_that_is_not_a_draft_is_not_a_draft(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        context = Context(
            engine=engine,
            env=env,
            channel=channel,
            session=Session(env=env, channel=channel, methods={}),
        )
        with pytest.raises(CommandRefused) as raised:
            start_review(context, {"review_id": str(review_id)})

    assert raised.value.key == "not_a_draft"


def test_start_of_an_unconfirmed_draft_is_not_confirmed(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        review_id = uuid.uuid4().hex
        create_draft(
            context,
            {
                "review_id": review_id,
                "path": str(_file(tmp_path)),
                "parties": [{"name": "Zebulon Quillfeather", "address": None, "yours": True}],
            },
        )
        with pytest.raises(CommandRefused) as raised:
            start_review(context, {"review_id": review_id})

    assert raised.value.key == "not_confirmed"


def test_resume_of_a_ready_review_is_not_interrupted(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        context = Context(
            engine=engine,
            env=env,
            channel=channel,
            session=Session(env=env, channel=channel, methods={}),
        )
        with pytest.raises(CommandRefused) as raised:
            resume_review(context, {"review_id": str(review_id)})

    assert raised.value.key == "not_interrupted"


def test_rerun_keeps_the_checks_that_still_apply(tmp_path: Path) -> None:
    client = RerunClient()
    env, review_id = _reviewed(tmp_path, client)
    with open_engine(env) as engine:
        engine.store.save_position_check(
            PositionCheck(
                review_id=review_id,
                position_id=PositionId("1"),
                schema_version=1,
                decision=CheckDecision.CHANGED,
                your_label=Level.PREFERRED,
                note=Wording(text="Kept my note.", written_by=WrittenBy.USER),
                changed_at=NOW,
            )
        )
    _save_suggestion(
        env,
        review_id,
        state=SuggestionState.CHECKED,
        flags=(),
        levels=(SuggestionLevel(position_id=PositionId("1"), level=Level.PREFERRED),),
    )
    _change_limit(env, review_id)
    with _context_for(env) as context:
        rerun_review(context, {"review_id": str(review_id)})
        _wait_for_the_run(context.session)

    with open_engine(env) as engine:
        checks = engine.store.load_position_checks(review_id)
        suggestions = engine.store.load_suggestions(review_id)

    assert len(checks) == 1
    assert checks[0].decision is None
    assert checks[0].note is not None
    assert checks[0].note.text == "Kept my note."
    assert suggestions[0].levels == (
        SuggestionLevel(position_id=PositionId("1"), level=Level.ACCEPTABLE),
    )


def test_refused_rerun_does_not_reset_the_checks(tmp_path: Path) -> None:
    client = RerunClient()
    env, review_id = _reviewed(tmp_path, client)
    with open_engine(env) as engine:
        engine.store.save_position_check(
            PositionCheck(
                review_id=review_id,
                position_id=PositionId("1"),
                schema_version=1,
                decision=CheckDecision.CHANGED,
                your_label=Level.PREFERRED,
                note=None,
                changed_at=NOW,
            )
        )
    _change_limit(env, review_id)
    closed = dataclasses.replace(env, ai_client=None)
    with _context_for(closed) as context, pytest.raises(CommandRefused) as raised:
        rerun_review(context, {"review_id": str(review_id)})

    with open_engine(env) as engine:
        checks = engine.store.load_position_checks(review_id)

    assert raised.value.key == "no_key"
    assert checks[0].decision is CheckDecision.CHANGED


def _events(out: io.BytesIO) -> list[dict[str, object]]:
    return [
        one
        for one in (json.loads(line) for line in out.getvalue().splitlines())
        if one.get("type") == "event"
    ]


def _sent_steps(context: Context, review_id: str) -> Sequence[StepSpec]:
    from clause_tracer.cli.commands import sent_steps_for

    row = context.engine.store.load_review(ReviewId(review_id))
    assert row is not None
    return sent_steps_for(context.env, context.engine, row)


def _ready_draft(tmp_path: Path, client: ReplayAiClient) -> CliEnv:
    return make_env(tmp_path, ai_client=client)


def test_start_runs_the_sample_review_to_ready(tmp_path: Path) -> None:
    client = ReplayAiClient(sample_recordings())
    env = _ready_draft(tmp_path, client)
    out = io.BytesIO()
    with _context_of(env, out) as context:
        review_id = _confirmed_draft(context, tmp_path)
        steps = _sent_steps(context, review_id)
        start_review(context, {"review_id": review_id})
        _wait_for_the_run(context.session)

    events = _events(out)
    started = [event["step"] for event in events if event["event"] == "step_started"]
    assert started == [step.name for step in steps]
    assert events[-1]["event"] == "review_ready"
    assert [event["event"] for event in events].count("review_ready") == 1


def test_resume_of_an_interrupted_review_finishes_it(tmp_path: Path) -> None:
    client = ReplayAiClient(sample_recordings())
    env = _ready_draft(tmp_path, client)
    out = io.BytesIO()
    with _context_of(env, out) as context:
        review_id = _confirmed_draft(context, tmp_path)
        client.fail_next(NetworkUnavailableError)
        start_review(context, {"review_id": review_id})
        _wait_for_the_run(context.session)
        row = context.engine.store.load_review(ReviewId(review_id))
        assert row is not None
        assert row.status is ReviewStatus.INTERRUPTED

        resume_review(context, {"review_id": review_id})
        _wait_for_the_run(context.session)
        row = context.engine.store.load_review(ReviewId(review_id))
        assert row is not None
        assert row.status is ReviewStatus.READY_TO_CHECK

    names = [event["event"] for event in _events(out)]
    assert "review_interrupted" in names
    assert names[-1] == "review_ready"


def test_second_start_while_running_is_review_running(tmp_path: Path) -> None:
    client = _BlockingClient(ReplayAiClient(sample_recordings()))
    env = make_env(tmp_path, ai_client=client)
    with _context_for(env) as context:
        review_id = _confirmed_draft(context, tmp_path)
        start_review(context, {"review_id": review_id})
        assert client.reached.wait(10)
        with pytest.raises(ReviewRunning):
            start_review(context, {"review_id": review_id})
        client.release.set()
        _wait_for_the_run(context.session)


@pytest.mark.parametrize("again", [False, True], ids=["start", "rerun"])
def test_days_changed_during_a_run_stay_after_it(tmp_path: Path, again: bool) -> None:
    client = _BlockingClient(ReplayAiClient(sample_recordings()))
    if again:
        env, review_id = _reviewed(tmp_path, RerunClient())
        # Only the check of a suggestion asks the AI again when a limit changed.
        _save_suggestion(
            env,
            review_id,
            state=SuggestionState.CHECKED,
            flags=(),
            levels=(SuggestionLevel(position_id=PositionId("1"), level=Level.PREFERRED),),
        )
        client = _BlockingClient(RerunClient())
        env = dataclasses.replace(env, ai_client=client)
        _change_limit(env, review_id)
    else:
        env = make_env(tmp_path, ai_client=client)
    with _context_for(env) as context:
        if again:
            rerun_review(context, {"review_id": str(review_id)})
        else:
            start_review(context, {"review_id": _confirmed_draft(context, tmp_path)})
        assert client.reached.wait(10)
        set_settings(context, {"auto_delete_days": 90})
        client.release.set()
        _wait_for_the_run(context.session)
        policy = context.engine.store.load_auto_delete_policy()

    assert policy is not None
    assert policy.days == 90


def test_cancel_ends_the_run_interrupted(tmp_path: Path) -> None:
    client = _BlockingClient(ReplayAiClient(sample_recordings()))
    env = make_env(tmp_path, ai_client=client)
    out = io.BytesIO()
    with _context_of(env, out) as context:
        review_id = _confirmed_draft(context, tmp_path)
        start_review(context, {"review_id": review_id})
        assert client.reached.wait(10)
        assert context.session.cancel({"review_id": review_id}) == {"cancelling": True}
        client.release.set()
        _wait_for_the_run(context.session)
        row = context.engine.store.load_review(ReviewId(review_id))

    assert row is not None
    assert row.status is ReviewStatus.INTERRUPTED
    interrupted = [event for event in _events(out) if event["event"] == "review_interrupted"]
    assert len(interrupted) == 1


def test_events_of_a_run_hold_no_money_key(tmp_path: Path) -> None:
    client = ReplayAiClient(sample_recordings())
    env = _ready_draft(tmp_path, client)
    out = io.BytesIO()
    with _context_of(env, out) as context:
        review_id = _confirmed_draft(context, tmp_path)
        start_review(context, {"review_id": review_id})
        _wait_for_the_run(context.session)

    events = _events(out)
    assert events
    assert not any(has_money_key(event) for event in events)


def test_set_private_mode_off_on_an_interrupted_review_is_saved(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    client = cast(ReplayAiClient, env.ai_client)
    unused_before = client.unused_keys()
    with _context_for(env) as context:
        store = context.engine.store
        store.set_status(ReviewId(review_id), ReviewStatus.RUNNING, env.clock.now())
        store.set_status(ReviewId(review_id), ReviewStatus.INTERRUPTED, env.clock.now())
        answer = set_private_mode(context, {"review_id": str(review_id), "private_mode": "off"})
        row = context.engine.store.load_review(ReviewId(review_id))

    assert answer == {"private_mode": "off"}
    assert row is not None
    assert row.privacy_mode is PrivacyMode.OFF
    assert client.unused_keys() == unused_before


def test_set_private_mode_while_running_is_review_running(tmp_path: Path) -> None:
    client = _BlockingClient(ReplayAiClient(sample_recordings()))
    env = make_env(tmp_path, ai_client=client)
    with _context_for(env) as context:
        review_id = _confirmed_draft(context, tmp_path)
        start_review(context, {"review_id": review_id})
        assert client.reached.wait(10)
        with pytest.raises(ReviewRunning):
            set_private_mode(context, {"review_id": review_id, "private_mode": "off"})
        client.release.set()
        _wait_for_the_run(context.session)
