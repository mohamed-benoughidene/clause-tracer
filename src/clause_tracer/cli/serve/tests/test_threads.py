"""One store connection for each thread (S12A-M2-T6)."""

import io
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
import sqlcipher3

from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.events import StepStarted
from clause_tracer.cli.serve.threads import thread_engine
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.steps_for_tests import RecordingSink, make_row
from clause_tracer.core import ReviewId


def _in_a_thread(work: Callable[[], object]) -> object:
    outcome: dict[str, object] = {}

    def run() -> None:
        try:
            outcome["result"] = work()
        except BaseException as error:  # noqa: BLE001 - the test reads it back
            outcome["error"] = error

    thread = threading.Thread(target=run)
    thread.start()
    thread.join(timeout=20)
    error = outcome.get("error")
    if isinstance(error, BaseException):
        raise error
    return outcome.get("result")


def test_thread_engine_reads_what_the_base_wrote(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    with open_engine(env) as base:
        base.store.create_review(make_row("r1"))

        def work() -> object:
            with thread_engine(base, env) as engine:
                return engine.store.load_review(ReviewId("r1"))

        assert _in_a_thread(work) is not None


def test_thread_engine_writes_are_seen_by_the_base(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    with open_engine(env) as base:

        def work() -> None:
            with thread_engine(base, env) as engine:
                engine.store.create_review(make_row("r2"))

        _in_a_thread(work)
        assert ReviewId("r2") in base.store.list_reviews()


def test_two_threads_write_at_once_with_no_error(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    with open_engine(env) as base:
        errors: list[BaseException] = []

        def work(start: int) -> None:
            try:
                with thread_engine(base, env) as engine:
                    for number in range(100):
                        engine.store.create_review(make_row(f"t{start}-{number}"))
            except BaseException as error:  # noqa: BLE001 - the test reads it back
                errors.append(error)

        threads = [threading.Thread(target=work, args=(start,)) for start in (0, 1)]
        for thread in threads:
            thread.start()
        for thread in threads:
            # Longer than a write waits for its turn, so a thread that is stuck can't look finished.
            thread.join(timeout=60)
        assert not any(thread.is_alive() for thread in threads)
        assert errors == []
        assert len(base.store.list_reviews()) == 200


def test_thread_engine_closes_its_database(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    with open_engine(env) as base:
        with thread_engine(base, env) as engine:
            database = engine.opened.database
        assert database._open is False


def test_the_base_store_refuses_use_from_another_thread(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    with open_engine(env) as base:

        def work() -> object:
            return base.opened.database.execute("SELECT 1")

        with pytest.raises(sqlcipher3.ProgrammingError):
            _in_a_thread(work)


def test_events_go_to_the_sink(tmp_path: Path) -> None:
    sink = RecordingSink()
    env = replace(make_env(tmp_path), event_sink=sink)
    with open_engine(env) as engine:
        engine.deps.events(StepStarted(review_id=ReviewId("r1"), step="s", index=1, total=2))
    assert len(sink.events) == 1
    assert isinstance(env.stderr, io.StringIO)
    assert env.stderr.getvalue() == ""
