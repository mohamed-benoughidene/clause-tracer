"""Tests for the run thread, cancel and one review at a time (S12A-M3-T5)."""

import io
import json
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from clause_tracer.cli.engine import Engine, open_engine
from clause_tracer.cli.events import StepStarted
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.errors import ReviewRunning
from clause_tracer.cli.serve.session import Session
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.steps_for_tests import make_row
from clause_tracer.core import ReviewId, ReviewStatus


@contextmanager
def _session(tmp_path: Path) -> Iterator[tuple[Session, io.BytesIO, Engine]]:
    env = make_env(tmp_path)
    out = io.BytesIO()
    session = Session(env=env, channel=Channel(out), methods={})
    with open_engine(env) as engine:
        session.engine = engine
        yield session, out, engine


def _review(engine: Engine) -> ReviewId:
    review_id = ReviewId(uuid.uuid4().hex)
    engine.store.create_review(make_row(str(review_id)))
    return review_id


def _messages(out: io.BytesIO) -> list[dict[str, object]]:
    return [json.loads(line) for line in out.getvalue().splitlines()]


def test_second_run_is_refused_with_review_running(tmp_path: Path) -> None:
    with _session(tmp_path) as (session, _out, engine):
        review_id = _review(engine)
        release = threading.Event()
        done = threading.Event()

        def work(_engine: Engine, _flag: object) -> ReviewStatus:
            release.wait()
            done.set()
            return ReviewStatus.INTERRUPTED

        session.start_run(review_id, work)  # type: ignore[arg-type]
        with pytest.raises(ReviewRunning):
            session.start_run(review_id, work)  # type: ignore[arg-type]
        release.set()
        done.wait(5)


def test_run_clears_its_state_when_done(tmp_path: Path) -> None:
    with _session(tmp_path) as (session, _out, engine):
        review_id = _review(engine)
        done = threading.Event()

        def work(_engine: Engine, _flag: object) -> ReviewStatus:
            done.set()
            return ReviewStatus.INTERRUPTED

        session.start_run(review_id, work)  # type: ignore[arg-type]
        done.wait(5)
        _join(session)
        assert session.run_thread is None
        assert session.run_review is None
        assert session.run_flag is None


def test_cancel_sets_the_flag_of_the_running_review(tmp_path: Path) -> None:
    with _session(tmp_path) as (session, _out, engine):
        review_id = _review(engine)
        done = threading.Event()

        def work(_engine: Engine, flag: object) -> ReviewStatus:
            while not flag():  # type: ignore[operator]
                time.sleep(0.005)
            done.set()
            return ReviewStatus.INTERRUPTED

        session.start_run(review_id, work)  # type: ignore[arg-type]
        assert session.cancel({"review_id": str(review_id)}) == {"cancelling": True}
        done.wait(5)
        _join(session)


def test_cancel_of_another_review_does_nothing(tmp_path: Path) -> None:
    with _session(tmp_path) as (session, _out, engine):
        review_id = _review(engine)
        release = threading.Event()
        done = threading.Event()

        def work(_engine: Engine, _flag: object) -> ReviewStatus:
            release.wait()
            done.set()
            return ReviewStatus.INTERRUPTED

        session.start_run(review_id, work)  # type: ignore[arg-type]
        assert session.cancel({"review_id": "b" * 32}) == {"cancelling": False}
        release.set()
        done.wait(5)
        _join(session)


def test_cancel_with_no_run_does_nothing(tmp_path: Path) -> None:
    with _session(tmp_path) as (session, _out, _engine):
        assert session.cancel({"review_id": "b" * 32}) == {"cancelling": False}


def test_work_that_raises_ends_the_run_failed_and_sends_review_failed(tmp_path: Path) -> None:
    with _session(tmp_path) as (session, out, engine):
        review_id = _review(engine)
        engine.store.set_status(review_id, ReviewStatus.RUNNING, session.env.clock.now())
        done = threading.Event()

        def work(_engine: Engine, _flag: object) -> ReviewStatus:
            done.set()
            raise ValueError("boom")

        session.start_run(review_id, work)  # type: ignore[arg-type]
        done.wait(5)
        _join(session)
        row = engine.store.load_review(review_id)
        events = [one for one in _messages(out) if one.get("type") == "event"]

    assert row is not None
    assert row.status is ReviewStatus.FAILED
    assert events[-1]["event"] == "review_failed"
    assert events[-1]["review_id"] == str(review_id)


def test_ready_work_sends_review_ready(tmp_path: Path) -> None:
    with _session(tmp_path) as (session, out, engine):
        review_id = _review(engine)
        done = threading.Event()

        def work(_engine: Engine, _flag: object) -> ReviewStatus:
            done.set()
            return ReviewStatus.READY_TO_CHECK

        session.start_run(review_id, work)  # type: ignore[arg-type]
        done.wait(5)
        _join(session)
        events = [one for one in _messages(out) if one.get("type") == "event"]

    assert events[-1] == {
        "protocol_version": "1.0.0",
        "type": "event",
        "event": "review_ready",
        "review_id": str(review_id),
    }


def test_cancel_running_joins_the_thread(tmp_path: Path) -> None:
    with _session(tmp_path) as (session, _out, engine):
        review_id = _review(engine)

        def work(_engine: Engine, flag: object) -> ReviewStatus:
            while not flag():  # type: ignore[operator]
                time.sleep(0.005)
            return ReviewStatus.INTERRUPTED

        session.start_run(review_id, work)  # type: ignore[arg-type]
        session.cancel_running()
        assert session.run_thread is None


def test_the_run_uses_its_own_store_connection(tmp_path: Path) -> None:
    with _session(tmp_path) as (session, _out, engine):
        review_id = _review(engine)
        seen: dict[str, object] = {}
        done = threading.Event()

        def work(run_engine: Engine, _flag: object) -> ReviewStatus:
            seen["thread"] = threading.get_ident()
            run_engine.store.create_review(make_row(uuid.uuid4().hex))
            done.set()
            return ReviewStatus.INTERRUPTED

        main_thread = threading.get_ident()
        session.start_run(review_id, work)  # type: ignore[arg-type]
        done.wait(5)
        _join(session)
        count = len(engine.store.list_reviews())

    assert seen["thread"] != main_thread
    assert count == 2


def test_events_of_a_run_have_the_review_id(tmp_path: Path) -> None:
    with _session(tmp_path) as (session, out, engine):
        review_id = _review(engine)
        done = threading.Event()

        def work(run_engine: Engine, _flag: object) -> ReviewStatus:
            run_engine.deps.events(StepStarted(review_id=review_id, step="split", index=1, total=1))
            done.set()
            return ReviewStatus.INTERRUPTED

        session.start_run(review_id, work)  # type: ignore[arg-type]
        done.wait(5)
        _join(session)
        events = [one for one in _messages(out) if one.get("type") == "event"]

    assert events
    assert all(one["review_id"] == str(review_id) for one in events)


def _join(session: Session) -> None:
    for _ in range(200):
        thread = session.run_thread
        if thread is not None:
            thread.join(timeout=5)
        if session.run_thread is None:
            return
        time.sleep(0.005)
    raise AssertionError("the run did not finish")
