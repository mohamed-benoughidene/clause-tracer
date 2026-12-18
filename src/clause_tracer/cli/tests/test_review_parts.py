"""Load the stored pieces of a finished review (S11-M6-T1)."""

from dataclasses import replace
from pathlib import Path

from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.review_parts import load_review_parts
from clause_tracer.cli.tests.sample_review_for_tests import run_sample
from clause_tracer.cli.tests.steps_for_tests import make_row
from clause_tracer.core import InMemoryReviewStore, RawKind, ReviewId, ReviewStatus


def test_the_parts_of_the_sample_review_load(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)

    with open_engine(env) as engine:
        parts = load_review_parts(engine.store, review_id)
        snapshot = engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)[-1]

    assert parts is not None
    assert [label.position_id for label in parts.labels] == [
        item.position.id for item in parts.inputs
    ]
    assert [item.position.id for item in parts.inputs] == [
        position.id for position in parts.playbook.positions
    ]
    assert len(parts.panels) == len(parts.labels)
    assert parts.as_of == snapshot.saved_at


def test_a_review_with_no_snapshot_gives_none() -> None:
    store = InMemoryReviewStore()
    row = make_row("review-1")
    store.create_review(row)

    assert load_review_parts(store, row.review_id) is None


def test_a_missing_step_gives_none(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    copy = InMemoryReviewStore()
    with open_engine(env) as engine:
        store = engine.store
        row = store.load_review(review_id)
        assert row is not None
        copy.create_review(replace(row, status=ReviewStatus.DRAFT))
        for record in store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT):
            copy.save_raw(record)
        for step in ("read", "split", "anonymise", "match", "extract", "judge", "links", "text"):
            derived = store.load_latest_derived(review_id, step)
            assert derived is not None
            copy.save_derived(derived)

    assert load_review_parts(copy, review_id) is None


def test_an_unknown_review_gives_none() -> None:
    assert load_review_parts(InMemoryReviewStore(), ReviewId("no-such-review")) is None
