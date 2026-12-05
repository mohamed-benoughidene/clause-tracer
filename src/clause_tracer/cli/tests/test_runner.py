"""The runner runs and saves steps (S6-M4-T11)."""

import pytest

from clause_tracer.cli.events import StepFinished, StepStarted
from clause_tracer.cli.runner import run_steps
from clause_tracer.cli.steps import StepSpec
from clause_tracer.cli.tests.steps_for_tests import (
    NOW,
    TEXT,
    RecordingSink,
    count_step,
    make_deps,
    make_row,
    never_cancelled,
    upper_step,
)
from clause_tracer.core import (
    InMemoryReviewStore,
    RawKind,
    RawRecord,
    RecordId,
    ReviewCancelled,
    ReviewId,
    ReviewNotFoundError,
    ReviewStatus,
    Wording,
)

REVIEW = ReviewId("review-1")


def _store() -> InMemoryReviewStore:
    store = InMemoryReviewStore()
    store.create_review(make_row("review-1"))
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-1"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.PASTED_TEXT,
            payload=TEXT,
            saved_at=NOW,
        )
    )
    return store


def _add_raw(store: InMemoryReviewStore, record_id: str, payload: bytes) -> None:
    store.save_raw(
        RawRecord(
            record_id=RecordId(record_id),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.PASTED_TEXT,
            payload=payload,
            saved_at=NOW,
        )
    )


def test_steps_run_in_order_and_save_each() -> None:
    store = _store()
    runs: list[str] = []
    sink = RecordingSink()
    deps = make_deps(store, events=sink)
    outputs = run_steps(
        REVIEW, [count_step(runs=runs), upper_step(runs=runs)], deps, never_cancelled
    )
    assert runs == ["count", "upper"]
    assert [type(event) for event in sink.events] == [
        StepStarted,
        StepFinished,
        StepStarted,
        StepFinished,
    ]
    started = [event for event in sink.events if isinstance(event, StepStarted)]
    finished = [event for event in sink.events if isinstance(event, StepFinished)]
    assert [event.index for event in started] == [1, 2]
    assert [event.total for event in started] == [2, 2]
    assert [event.from_store for event in finished] == [False, False]
    assert store.load_latest_derived(REVIEW, "count") is not None
    assert store.load_latest_derived(REVIEW, "upper") is not None
    assert isinstance(outputs["upper"], Wording)
    assert outputs["upper"].text == "26!"


def test_second_run_loads_from_the_store() -> None:
    store = _store()
    runs: list[str] = []
    deps = make_deps(store)
    steps = [count_step(runs=runs), upper_step(runs=runs)]
    run_steps(REVIEW, steps, deps, never_cancelled)
    runs.clear()
    sink = RecordingSink()
    run_steps(REVIEW, steps, make_deps(store, events=sink), never_cancelled)
    assert runs == []
    finished = [event for event in sink.events if isinstance(event, StepFinished)]
    assert [event.from_store for event in finished] == [True, True]


def test_new_version_runs_again() -> None:
    store = _store()
    runs: list[str] = []
    deps = make_deps(store)
    run_steps(REVIEW, [count_step(runs=runs), upper_step(runs=runs)], deps, never_cancelled)
    run_steps(
        REVIEW,
        [count_step(version=2, runs=runs), upper_step(runs=runs)],
        deps,
        never_cancelled,
    )
    assert runs == ["count", "upper", "count"]


def test_changed_input_runs_again() -> None:
    store = _store()
    runs: list[str] = []
    deps = make_deps(store)
    steps = [count_step(runs=runs), upper_step(runs=runs)]
    run_steps(REVIEW, steps, deps, never_cancelled)
    _add_raw(store, "raw-2", b"Second text.")
    run_steps(REVIEW, steps, deps, never_cancelled)
    assert runs == ["count", "upper", "count", "upper"]


def test_status_does_not_change() -> None:
    store = _store()
    run_steps(REVIEW, [count_step()], make_deps(store), never_cancelled)
    row = store.load_review(REVIEW)
    assert row is not None
    assert row.status is ReviewStatus.DRAFT


def test_later_input_is_refused() -> None:
    store = _store()
    runs: list[str] = []
    with pytest.raises(ValueError, match="does not run before it"):
        run_steps(
            REVIEW,
            [upper_step(runs=runs), count_step(runs=runs)],
            make_deps(store),
            never_cancelled,
        )
    assert runs == []


def test_same_name_twice_is_refused() -> None:
    store = _store()
    with pytest.raises(ValueError, match="two steps have the same name"):
        run_steps(REVIEW, [count_step(), count_step()], make_deps(store), never_cancelled)


def test_wrong_shape_is_refused() -> None:
    store = _store()
    bad = StepSpec(
        name="bad",
        version=1,
        output_shape=Wording,
        output_many=False,
        prompt_hash=None,
        raw_inputs=(),
        step_inputs=(),
        run=lambda call: "nope",
    )
    with pytest.raises(TypeError, match="step bad returned the wrong shape"):
        run_steps(REVIEW, [bad], make_deps(store), never_cancelled)
    assert store.load_latest_derived(REVIEW, "bad") is None


def test_cancel_stops_before_the_next_step() -> None:
    store = _store()
    runs: list[str] = []
    with pytest.raises(ReviewCancelled) as raised:
        run_steps(
            REVIEW,
            [count_step(runs=runs), upper_step(runs=runs)],
            make_deps(store),
            lambda: "count" in runs,
        )
    assert raised.value.context == {"review_id": "review-1", "step": "upper", "index": 2}
    assert store.load_latest_derived(REVIEW, "count") is not None
    assert store.load_latest_derived(REVIEW, "upper") is None


def test_unknown_review_raises() -> None:
    store = _store()
    with pytest.raises(ReviewNotFoundError) as raised:
        run_steps(ReviewId("review-9"), [count_step()], make_deps(store), never_cancelled)
    assert raised.value.context == {"review_id": "review-9"}


def test_reviews_share_nothing() -> None:
    store = _store()
    store.create_review(make_row("review-2"))
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-2"),
            schema_version=1,
            review_id=ReviewId("review-2"),
            kind=RawKind.PASTED_TEXT,
            payload=b"Short.",
            saved_at=NOW,
        )
    )
    runs: list[str] = []
    deps = make_deps(store)
    steps = [count_step(runs=runs), upper_step(runs=runs)]
    first = run_steps(REVIEW, steps, deps, never_cancelled)
    second = run_steps(ReviewId("review-2"), steps, deps, never_cancelled)
    assert runs == ["count", "upper", "count", "upper"]
    assert isinstance(first["upper"], Wording)
    assert isinstance(second["upper"], Wording)
    assert first["upper"].text == "26!"
    assert second["upper"].text == "6!"
    assert store.load_latest_derived(ReviewId("review-2"), "count") is not None
