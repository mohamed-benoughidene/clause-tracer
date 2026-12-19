"""Tests for the run handlers (S12A-M3-T8)."""

import io
import shutil
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.handlers_draft import create_draft, update_draft
from clause_tracer.cli.serve.handlers_run import resume_review, start_review
from clause_tracer.cli.serve.session import Context, Session
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT, run_sample


@contextmanager
def _context(tmp_path: Path) -> Iterator[Context]:
    env = make_env(tmp_path)
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        session.engine = engine
        yield Context(engine=engine, env=env, channel=channel, session=session)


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
