"""Tests for the run handlers (S12A-M3-T8)."""

import io
import shutil
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.handlers_draft import create_draft, update_draft
from clause_tracer.cli.serve.handlers_run import rerun_review, resume_review, start_review
from clause_tracer.cli.serve.session import Context, Session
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
    CheckDecision,
    Level,
    PositionCheck,
    PositionId,
    SuggestionLevel,
    SuggestionState,
    Wording,
    WrittenBy,
)


@contextmanager
def _context_for(env: CliEnv) -> Iterator[Context]:
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        session.engine = engine
        yield Context(engine=engine, env=env, channel=channel, session=session)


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


def test_start_with_no_client_is_sending_closed(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        review_id = _confirmed_draft(context, tmp_path)
        with pytest.raises(CommandRefused) as raised:
            start_review(context, {"review_id": review_id})

    assert raised.value.key == "sending_closed"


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
