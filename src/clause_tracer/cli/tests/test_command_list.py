"""The `list` command (S6-M5-T11)."""

import dataclasses
import io
from pathlib import Path
from typing import cast

import pytest

import clause_tracer.ingest
from clause_tracer.adapters.storage.review_store import SqlCipherReviewStore
from clause_tracer.cli.commands import list_reviews, review
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.core import ReviewId, ReviewRow, StorageCorruptError

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"


def _stdout(env: CliEnv) -> str:
    return cast(io.StringIO, env.stdout).getvalue()


def _reviewed(
    tmp_path: Path, count: int = 1, *, stdout_is_terminal: bool = True
) -> tuple[CliEnv, list[ReviewId]]:
    env = make_env(tmp_path, stdout_is_terminal=stdout_is_terminal)
    for _ in range(count):
        review(env, input_path=SAMPLE_CONTRACT, playbook_path=None)
    with open_engine(env) as engine:
        ids = list(engine.store.list_reviews())
    stream = cast(io.StringIO, env.stdout)
    stream.seek(0)
    stream.truncate(0)
    return env, ids


def test_empty_store(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    with open_engine(env):
        pass
    assert list_reviews(env) is ExitCode.OK
    assert _stdout(env) == "No reviews yet.\n"


def test_one_line_per_review_sorted_by_id(tmp_path: Path) -> None:
    env, ids = _reviewed(tmp_path, count=2)
    assert list_reviews(env) is ExitCode.OK
    lines = _stdout(env).splitlines()
    assert len(lines) == 2
    assert [line.split(":")[0].removeprefix("Review ") for line in lines] == sorted(ids)
    for line in lines:
        assert "developer-agreement.txt, Draft, last changed 2026-11-16" in line


def test_name_only_on_a_terminal(tmp_path: Path) -> None:
    env, _ = _reviewed(tmp_path, stdout_is_terminal=False)
    assert list_reviews(env) is ExitCode.OK
    assert "developer-agreement.txt" not in _stdout(env)


def test_listing_changes_nothing(tmp_path: Path) -> None:
    env, ids = _reviewed(tmp_path)
    with open_engine(env) as engine:
        before = engine.store.load_review(ids[0])
    assert before is not None
    assert list_reviews(env) is ExitCode.OK
    with open_engine(env) as engine:
        after = engine.store.load_review(ids[0])
    assert after is not None
    assert after.last_change == before.last_change


def test_damaged_review_does_not_stop_the_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env, ids = _reviewed(tmp_path, count=2)
    first, second = sorted(ids)
    real = SqlCipherReviewStore.load_review

    def fake(self: SqlCipherReviewStore, review_id: ReviewId) -> ReviewRow | None:
        if review_id == first:
            raise StorageCorruptError({"part": "blob"})
        return real(self, review_id)

    monkeypatch.setattr(SqlCipherReviewStore, "load_review", fake)
    assert list_reviews(env) is ExitCode.OK
    text = _stdout(env)
    assert f"Review {first}: this review is damaged" in text
    assert f"Review {second}: developer-agreement.txt" in text


def test_damaged_database_stops_the_list(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env, ids = _reviewed(tmp_path, count=2)
    first = sorted(ids)[0]

    def fake(self: SqlCipherReviewStore, review_id: ReviewId) -> ReviewRow | None:
        if review_id == first:
            raise StorageCorruptError({"part": "database"})
        return None

    monkeypatch.setattr(SqlCipherReviewStore, "load_review", fake)
    with pytest.raises(StorageCorruptError):
        list_reviews(env)


def test_name_has_no_control_characters(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env, _ = _reviewed(tmp_path)
    real = SqlCipherReviewStore.load_review

    def fake(self: SqlCipherReviewStore, review_id: ReviewId) -> ReviewRow | None:
        row = real(self, review_id)
        if row is None:
            return None
        return dataclasses.replace(row, name="a\x1bb.txt")

    monkeypatch.setattr(SqlCipherReviewStore, "load_review", fake)
    assert list_reviews(env) is ExitCode.OK
    text = _stdout(env)
    assert "a b.txt" in text
    assert "\x1b" not in text
