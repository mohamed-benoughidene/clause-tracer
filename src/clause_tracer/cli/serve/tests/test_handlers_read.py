"""Tests for the read handlers (S12A-M3-T4)."""

import dataclasses
import io
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path
from typing import cast

import pytest

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.events_out import has_money_key
from clause_tracer.cli.serve.handlers_read import get_review, list_reviews, restore_text
from clause_tracer.cli.serve.session import Context, Session
from clause_tracer.cli.serve.wire import FRAMING_BAD_PARAMS, Fault
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.sample_review_for_tests import run_sample
from clause_tracer.cli.tests.steps_for_tests import NOW, make_row
from clause_tracer.core import (
    ReviewNotFoundError,
    ReviewStatus,
    SentTextRecord,
    days_in_force,
    due_at,
)


@contextmanager
def _context(env: CliEnv) -> Iterator[Context]:
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        yield Context(engine=engine, env=env, channel=channel, session=session)


def _engine_context(tmp_path: Path) -> AbstractContextManager[Context]:
    return _context(make_env(tmp_path))


def test_list_is_empty_for_a_new_store(tmp_path: Path) -> None:
    with _engine_context(tmp_path) as context:
        assert list_reviews(context, {}) == {"reviews": []}


def test_list_is_sorted_newest_change_first(tmp_path: Path) -> None:
    with _engine_context(tmp_path) as context:
        older = dataclasses.replace(
            make_row("a" * 32, name="Older"),
            last_change=NOW,
        )
        newer = dataclasses.replace(
            make_row("b" * 32, name="Newer"),
            last_change=NOW.replace(day=NOW.day + 1),
        )
        context.engine.store.create_review(older)
        context.engine.store.create_review(newer)

        reviews = cast("list[dict[str, object]]", list_reviews(context, {})["reviews"])

    assert [entry["name"] for entry in reviews] == ["Newer", "Older"]


def test_list_entry_has_the_auto_delete_date(tmp_path: Path) -> None:
    with _engine_context(tmp_path) as context:
        row = make_row("a" * 32)
        context.engine.store.create_review(row)
        now = context.env.clock.now()
        policy = context.engine.store.load_auto_delete_policy()
        assert policy is not None
        expected = due_at(row.last_change, days_in_force(policy, now))
        entries = cast("list[dict[str, object]]", list_reviews(context, {})["reviews"])
        entry = entries[0]

    assert entry["auto_delete_at"] == expected.isoformat()


def test_running_review_has_no_auto_delete_date(tmp_path: Path) -> None:
    with _engine_context(tmp_path) as context:
        row = make_row("a" * 32)
        context.engine.store.create_review(row)
        context.engine.store.set_status(
            row.review_id, ReviewStatus.RUNNING, context.env.clock.now()
        )
        entries = cast("list[dict[str, object]]", list_reviews(context, {})["reviews"])
        entry = entries[0]

    assert entry["auto_delete_at"] is None


def test_get_review_of_a_ready_review_has_every_step(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    with _context(env) as context:
        review = get_review(context, {"review_id": str(review_id)})["review"]

    assert set(review["derived"]) == {  # type: ignore[index]
        "read",
        "split",
        "links",
        "find",
        "group",
        "anonymise",
        "sent_text",
        "match",
        "extract",
        "judge",
        "text",
        "types",
    }


def test_get_review_has_no_money_key_and_no_record(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    with _context(env) as context:
        result = get_review(context, {"review_id": str(review_id)})

    assert not has_money_key(result)
    assert "records" not in result["review"]  # type: ignore[operator]


def test_get_review_missing_is_review_not_found(tmp_path: Path) -> None:
    with _engine_context(tmp_path) as context, pytest.raises(ReviewNotFoundError):
        get_review(context, {"review_id": "a" * 32})


def test_restore_text_puts_names_back(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    with _context(env) as context:
        record = context.engine.store.load_latest_derived(review_id, "sent_text")
        assert record is not None
        sent = decode(record.output, SentTextRecord, part="derived")
        restored = restore_text(context, {"review_id": str(review_id), "texts": [sent.text]})

    assert "Karim Benali" in restored["texts"][0]  # type: ignore[index]


def test_restore_text_without_a_confirmed_list_returns_the_texts(tmp_path: Path) -> None:
    with _engine_context(tmp_path) as context:
        context.engine.store.create_review(make_row("a" * 32))
        result = restore_text(context, {"review_id": "a" * 32, "texts": ["Person 1"]})

    assert result == {"texts": ["Person 1"]}


def test_restore_text_too_many_texts(tmp_path: Path) -> None:
    with _engine_context(tmp_path) as context:
        context.engine.store.create_review(make_row("a" * 32))
        with pytest.raises(Fault) as raised:
            restore_text(context, {"review_id": "a" * 32, "texts": ["x"] * 201})

    assert raised.value.code == FRAMING_BAD_PARAMS
