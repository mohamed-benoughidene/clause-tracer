"""The `send` and `resume` commands (S6-M5-T10)."""

import io
from datetime import timedelta
from pathlib import Path
from typing import cast

import pytest

import clause_tracer.ingest
from clause_tracer.adapters.keyring import InMemoryPasswordBackend
from clause_tracer.adapters.storage.codec import encode
from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli._wiring import CancelFlag
from clause_tracer.cli.commands import privacy, resume, review, send
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.starter import load_starter
from clause_tracer.cli.steps import StepCall, StepSpec
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.cli.tests.steps_for_tests import (
    NOW,
    CountingClient,
    RoutingAiClient,
    echo_step,
    extract_replies,
    judge_replies,
    match_replies,
    text_replies,
    types_replies,
)
from clause_tracer.core import (
    AiClient,
    Document,
    EmptyInputError,
    FixedClock,
    RateLimitedError,
    RawKind,
    ReviewId,
    ReviewStatus,
    StorageCorruptError,
    UnreadableFileError,
    Wording,
    WrittenBy,
    without_why_notes,
)
from clause_tracer.ingest import read_file

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
SAMPLE_PLAYBOOK = Path(__file__).parents[1] / "samples" / "one-position.ctplaybook"


class CountingReader:
    """An in-process reader that records each name it is given."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(self, data: bytes, *, name: str) -> Document:
        self.calls.append(name)
        return read_file(data, name=name)


def _stdout(env: CliEnv) -> str:
    return cast(io.StringIO, env.stdout).getvalue()


def _stderr(env: CliEnv) -> str:
    return cast(io.StringIO, env.stderr).getvalue()


def _latest_id(env: CliEnv) -> ReviewId:
    with open_engine(env) as engine:
        return engine.store.list_reviews()[-1]


def _prepared(
    tmp_path: Path,
    *,
    backend: InMemoryPasswordBackend | None = None,
    reader: CountingReader | None = None,
    extra_steps: tuple[StepSpec, ...] = (),
    ai_client: AiClient | None = None,
    cancel_flag: CancelFlag | None = None,
    clock: FixedClock | None = None,
    playbook_path: Path | None = None,
) -> tuple[CliEnv, ReviewId]:
    env = make_env(
        tmp_path,
        backend=backend,
        reader=reader,
        extra_steps=extra_steps,
        ai_client=ai_client,
        cancel_flag=cancel_flag,
        clock=clock,
    )
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=playbook_path)
    review_id = _latest_id(env)
    type_one_party(env, review_id)
    privacy(env, review_id=review_id, confirm=True)
    return env, review_id


def test_send_runs_to_ready_to_check(tmp_path: Path) -> None:
    env, review_id = _prepared(tmp_path, ai_client=CountingClient())
    assert send(env, review_id=review_id) is ExitCode.OK
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.READY_TO_CHECK
        snapshot = engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)
        assert len(snapshot) == 1
        assert snapshot[0].payload == encode(without_why_notes(load_starter()))
        assert engine.store.load_latest_derived(review_id, "anonymise") is not None
    assert "Review" in _stdout(env) and "is ready to check." in _stdout(env)


def test_send_before_confirm_is_refused(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=None)
    review_id = _latest_id(env)
    with pytest.raises(CommandRefused) as raised:
        send(env, review_id=review_id)
    assert raised.value.key == "not_confirmed"
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.DRAFT


def test_send_with_a_deleted_playbook_is_refused(tmp_path: Path) -> None:
    env, review_id = _prepared(tmp_path, playbook_path=SAMPLE_PLAYBOOK)
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        engine.store.delete_playbook(row.playbook_id)
    with pytest.raises(CommandRefused) as raised:
        send(env, review_id=review_id)
    assert raised.value.key == "pick_playbook"


def test_send_without_an_ai_client_is_no_key_and_keeps_the_status(tmp_path: Path) -> None:
    env, review_id = _prepared(tmp_path, ai_client=None)
    with pytest.raises(CommandRefused) as raised:
        send(env, review_id=review_id)
    assert raised.value.key == "no_key"
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is not ReviewStatus.RUNNING


def test_send_twice_is_refused(tmp_path: Path) -> None:
    env, review_id = _prepared(tmp_path, ai_client=CountingClient())
    assert send(env, review_id=review_id) is ExitCode.OK
    with pytest.raises(CommandRefused) as raised:
        send(env, review_id=review_id)
    assert raised.value.key == "not_a_draft"
    assert raised.value.values["status"] == "Ready to check"


def test_cancel_interrupts(tmp_path: Path) -> None:
    flag = CancelFlag()
    client = CountingClient()
    client.on_call = lambda number: flag.set()
    env, review_id = _prepared(
        tmp_path,
        extra_steps=(echo_step(),),
        ai_client=client,
        cancel_flag=flag,
    )
    assert send(env, review_id=review_id) is ExitCode.INTERRUPTED
    assert "stopped at step 8" in _stderr(env)
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.INTERRUPTED


def test_a_rate_limit_stops_the_review_and_prints_the_wait(tmp_path: Path) -> None:
    client = CountingClient()
    client.fail_at = {1: RateLimitedError(retry_after_seconds=30)}
    env, review_id = _prepared(tmp_path, extra_steps=(echo_step(),), ai_client=client)
    assert send(env, review_id=review_id) is ExitCode.MODEL_SERVICE
    printed = _stderr(env)
    assert "asked for a wait of 30 seconds" in printed
    assert f"clause-tracer resume --review {review_id}" in printed
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.INTERRUPTED


def test_resume_finishes_without_repeating(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    reader = CountingReader()
    flag = CancelFlag()
    client = CountingClient()
    client.on_call = lambda number: flag.set()
    env, review_id = _prepared(
        tmp_path,
        backend=backend,
        reader=reader,
        extra_steps=(echo_step(),),
        ai_client=client,
        cancel_flag=flag,
    )
    assert send(env, review_id=review_id) is ExitCode.INTERRUPTED

    later_client = CountingClient()
    later = make_env(
        tmp_path,
        backend=backend,
        reader=reader,
        extra_steps=(echo_step(),),
        ai_client=RoutingAiClient(
            match=ScriptedAi(match_replies()),
            other=later_client,
            extract=ScriptedAi(extract_replies()),
            judge=ScriptedAi(judge_replies()),
            text=ScriptedAi(text_replies()),
            types=ScriptedAi(types_replies()),
        ),
    )
    assert resume(later, review_id=review_id) is ExitCode.OK
    assert len(later_client.requests) == 2
    assert reader.calls == ["developer-agreement.txt"]
    with open_engine(later) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.READY_TO_CHECK


def _failing_once() -> StepSpec:
    failed = False

    def run(call: StepCall) -> Wording:
        nonlocal failed
        if not failed:
            failed = True
            raise EmptyInputError()
        return Wording(text="ok", written_by=WrittenBy.CODE)

    return StepSpec(
        name="flaky",
        version=1,
        output_shape=Wording,
        output_many=False,
        prompt_hash=None,
        raw_inputs=(),
        step_inputs=(),
        run=run,
    )


def test_retry_a_failed_review(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    flaky = _failing_once()
    env, review_id = _prepared(
        tmp_path,
        backend=backend,
        extra_steps=(flaky,),
        ai_client=CountingClient(),
    )
    assert send(env, review_id=review_id) is ExitCode.INPUT_FILE
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.FAILED

    later = make_env(
        tmp_path,
        backend=backend,
        extra_steps=(flaky,),
        ai_client=CountingClient(),
    )
    assert resume(later, review_id=review_id) is ExitCode.OK
    with open_engine(later) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.READY_TO_CHECK


def _slow_page_step() -> StepSpec:
    def run(call: StepCall) -> Wording:
        raise UnreadableFileError({"reason": "page_too_slow", "page": 5})

    return StepSpec(
        name="slow",
        version=1,
        output_shape=Wording,
        output_many=False,
        prompt_hash=None,
        raw_inputs=(),
        step_inputs=(),
        run=run,
    )


def test_slow_page_in_a_sent_run_names_the_page(tmp_path: Path) -> None:
    env, review_id = _prepared(
        tmp_path,
        extra_steps=(_slow_page_step(),),
        ai_client=CountingClient(),
    )
    assert send(env, review_id=review_id) is ExitCode.INPUT_FILE
    assert "Reading page 5" in _stderr(env)
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.FAILED


def test_resume_a_draft_is_refused(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=None)
    review_id = _latest_id(env)
    with pytest.raises(CommandRefused) as raised:
        resume(env, review_id=review_id)
    assert raised.value.key == "not_interrupted"
    assert raised.value.values["status"] == "Draft"


def test_send_restarts_the_clock(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    env, review_id = _prepared(tmp_path, backend=backend, ai_client=CountingClient())
    later = make_env(
        tmp_path,
        backend=backend,
        clock=FixedClock(NOW + timedelta(days=10)),
        ai_client=CountingClient(),
    )
    assert send(later, review_id=review_id) is ExitCode.OK
    with open_engine(later) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.last_change == NOW + timedelta(days=10)


def test_auto_delete_fault_does_not_hide_the_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env, review_id = _prepared(tmp_path, ai_client=CountingClient())

    def failing(*args: object, **kwargs: object) -> object:
        raise StorageCorruptError({"part": "database"})

    monkeypatch.setattr("clause_tracer.cli.commands.run_auto_delete", failing)
    with pytest.raises(StorageCorruptError):
        send(env, review_id=review_id)
    assert "is ready to check." in _stdout(env)
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.READY_TO_CHECK
