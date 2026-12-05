"""The engine: start, auto-delete and "Delete all reviews" (S6-M5-T7)."""

import dataclasses
import signal
from datetime import timedelta
from pathlib import Path

import pytest

from clause_tracer.adapters.keyring import InMemoryPasswordBackend
from clause_tracer.cli._wiring import CancelFlag
from clause_tracer.cli.engine import (
    ctrl_c_cancels,
    delete_all_reviews,
    open_engine,
)
from clause_tracer.cli.starter import STARTER_ID, load_starter
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.steps_for_tests import NOW, make_row
from clause_tracer.core import (
    ConfigError,
    EngineBusyError,
    FixedClock,
    ReviewId,
    ReviewRow,
    ReviewStatus,
    ReviewStore,
    StorageCorruptError,
)


def _old_row(review_id: str, *, days: int) -> ReviewRow:
    old = NOW - timedelta(days=days)
    return dataclasses.replace(make_row(review_id), created_at=old, last_change=old)


def _make_review(store: ReviewStore, row: ReviewRow, *, running: bool = False) -> ReviewId:
    store.create_review(row)
    if running:
        store.set_status(row.review_id, ReviewStatus.RUNNING, row.last_change)
    return row.review_id


def test_start_makes_the_folder_store_and_starter(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    with open_engine(env) as engine:
        assert (tmp_path / "data").is_dir()
        assert engine.store.load_playbook(STARTER_ID) == load_starter()


def test_second_engine_is_refused(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    with open_engine(env), pytest.raises(EngineBusyError), open_engine(env):
        pass


def test_settings_error_comes_first(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    env.settings_path.write_text('{"auto_delete_days": 14}', encoding="utf-8")
    with pytest.raises(ConfigError), open_engine(env):
        pass
    assert not (tmp_path / "data").exists()


def test_start_sweeps_before_it_deletes(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    env = make_env(tmp_path, backend=backend)
    with open_engine(env) as engine:
        _make_review(engine.store, _old_row("review-1", days=40), running=True)
    with open_engine(env) as engine:
        assert engine.store.load_review(ReviewId("review-1")) is None


def test_auto_delete_at_start(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    env = make_env(tmp_path, backend=backend)
    with open_engine(env) as engine:
        _make_review(engine.store, _old_row("review-1", days=31))
        _make_review(engine.store, _old_row("review-2", days=29))
    with open_engine(env) as engine:
        assert engine.store.load_review(ReviewId("review-1")) is None
        assert engine.store.load_review(ReviewId("review-2")) is not None


def test_laptop_off_for_months(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    env = make_env(tmp_path, backend=backend)
    with open_engine(env) as engine:
        _make_review(engine.store, _old_row("review-1", days=200))
    with open_engine(env) as engine:
        assert engine.store.load_review(ReviewId("review-1")) is None
    log_text = (tmp_path / "data" / "logs" / "clause-tracer.log").read_text(encoding="utf-8")
    assert "count=1" in log_text


def test_lowered_setting_waits_three_days(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    ninety = make_env(tmp_path, settings={"auto_delete_days": 90}, backend=backend)
    with open_engine(ninety) as engine:
        _make_review(engine.store, _old_row("review-1", days=40))
    seven = make_env(tmp_path, settings={"auto_delete_days": 7}, backend=backend)
    with open_engine(seven) as engine:
        assert engine.store.load_review(ReviewId("review-1")) is not None
    later = make_env(
        tmp_path,
        settings={"auto_delete_days": 7},
        backend=backend,
        clock=FixedClock(NOW + timedelta(days=3)),
    )
    with open_engine(later) as engine:
        assert engine.store.load_review(ReviewId("review-1")) is None


def test_delete_all_reviews(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    with open_engine(env) as engine:
        _make_review(engine.store, make_row("review-1"))
        _make_review(engine.store, make_row("review-2"))
        engine.logger.info("a line")
        count = delete_all_reviews(engine.store, engine.data_dir, engine.logger)
        assert count == 2
        assert engine.store.list_reviews() == ()
        assert list((engine.data_dir / "logs").iterdir()) == []
        assert engine.store.load_playbook(STARTER_ID) == load_starter()
        assert engine.store.load_auto_delete_policy() is not None
        assert (engine.data_dir / "engine.lock").exists()


def test_ctrl_c_handler_is_restored() -> None:
    flag = CancelFlag()
    old = signal.getsignal(signal.SIGINT)
    with ctrl_c_cancels(flag, enabled=True):
        handler = signal.getsignal(signal.SIGINT)
        assert handler is not old
        assert callable(handler)
        handler(signal.SIGINT, None)
        assert flag()
    assert signal.getsignal(signal.SIGINT) is old


def test_failed_open_releases_the_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def failing(*args: object, **kwargs: object) -> object:
        raise StorageCorruptError({"part": "database"})

    monkeypatch.setattr("clause_tracer.cli.engine.open_or_create_store", failing)
    env = make_env(tmp_path)
    with pytest.raises(StorageCorruptError), open_engine(env):
        pass
    with pytest.raises(StorageCorruptError), open_engine(env):
        pass


def test_data_dir_that_is_a_file(tmp_path: Path) -> None:
    a_file = tmp_path / "data"
    a_file.write_text("x", encoding="utf-8")
    env = make_env(tmp_path)
    with pytest.raises(ConfigError) as raised, open_engine(env):
        pass
    assert raised.value.context == {"setting": "data_dir"}


@pytest.mark.parametrize("name", ["engine.lock", "logs"])
def test_data_dir_that_cannot_be_used(tmp_path: Path, name: str) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    blocker = data_dir / name
    if name == "logs":
        blocker.write_text("x", encoding="utf-8")
    else:
        blocker.mkdir()
    env = make_env(tmp_path)
    with pytest.raises(ConfigError) as raised, open_engine(env):
        pass
    assert raised.value.context == {"setting": "data_dir"}
    if blocker.is_dir():
        blocker.rmdir()
    else:
        blocker.unlink()
    with open_engine(env):
        pass
