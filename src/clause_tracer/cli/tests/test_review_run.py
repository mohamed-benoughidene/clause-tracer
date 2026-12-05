"""A sent run, its status and the start-up sweep (S6-M4-T13)."""

import dataclasses
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from clause_tracer.cli.engine_lock import EngineLock
from clause_tracer.cli.events import Event, EventSink, ReviewFailed, ReviewInterrupted, event_json
from clause_tracer.cli.runner import run_sent_review, sweep_running
from clause_tracer.cli.steps import StepCall, StepSpec
from clause_tracer.cli.tests.steps_for_tests import (
    NOW,
    TEXT,
    CountingClient,
    RecordingSink,
    count_step,
    echo_step,
    make_deps,
    make_row,
    never_cancelled,
)
from clause_tracer.core import (
    AiRecord,
    EmptyInputError,
    InMemoryReviewStore,
    NoCreditError,
    RateLimitedError,
    RawKind,
    RawRecord,
    RecordId,
    ReviewCancelled,
    ReviewId,
    ReviewStatus,
    StorageCorruptError,
    Wording,
)

REVIEW = ReviewId("review-1")
ERROR_CANARY = "Heron9Canary"


def _store(store: InMemoryReviewStore | None = None) -> InMemoryReviewStore:
    filled = store if store is not None else InMemoryReviewStore()
    filled.create_review(make_row("review-1"))
    filled.save_raw(
        RawRecord(
            record_id=RecordId("raw-1"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.PASTED_TEXT,
            payload=TEXT,
            saved_at=NOW,
        )
    )
    return filled


class _BreakingStore(InMemoryReviewStore):
    """A store whose AI records or review row can be made unreadable or unwritable."""

    def __init__(self) -> None:
        super().__init__()
        self.break_records = False
        self.break_status = False

    def load_records(self, review_id: ReviewId) -> tuple[AiRecord, ...]:
        if self.break_records:
            raise StorageCorruptError({"part": "ai_record"})
        return super().load_records(review_id)

    def set_status(self, review_id: ReviewId, status: ReviewStatus, at: datetime) -> None:
        if self.break_status:
            raise StorageCorruptError({"part": "review_row"})
        super().set_status(review_id, status, at)


def _refusing(refused: type) -> EventSink:
    """An event sink that cannot take an event of the refused kind."""

    def sink(event: Event) -> None:
        if isinstance(event, refused):
            raise BrokenPipeError

    return sink


def _running(store: InMemoryReviewStore) -> None:
    store.set_status(REVIEW, ReviewStatus.RUNNING, NOW)


def _raising_step(error: BaseException) -> StepSpec:
    def run(call: StepCall) -> object:
        raise error

    return StepSpec(
        name="bad",
        version=1,
        output_shape=Wording,
        output_many=False,
        prompt_hash=None,
        raw_inputs=(),
        step_inputs=(),
        run=run,
    )


def test_finished_run_is_ready_to_check() -> None:
    store = _store()
    _running(store)
    result = run_sent_review(
        REVIEW,
        [count_step(), echo_step()],
        make_deps(store, ai_client=CountingClient()),
        never_cancelled,
    )
    assert result.status is ReviewStatus.READY_TO_CHECK
    assert result.error is None
    assert result.cost is not None
    assert result.cost.known_usd == Decimal("0.0030")
    assert result.cost.unpriced_calls == 0


def test_model_error_interrupts() -> None:
    store = _store()
    _running(store)
    client = CountingClient()
    client.fail_at = {2: NoCreditError()}
    sink = RecordingSink()
    result = run_sent_review(
        REVIEW,
        [count_step(), echo_step()],
        make_deps(store, ai_client=client, events=sink),
        never_cancelled,
    )
    assert result.status is ReviewStatus.INTERRUPTED
    events = [event for event in sink.events if isinstance(event, ReviewInterrupted)]
    assert len(events) == 1
    assert events[0].code == "no_credit"
    assert events[0].step == "echo"
    assert events[0].index == 2
    assert events[0].known_usd == Decimal("0.0010")
    assert events[0].unpriced_calls == 1


def test_rate_limit_interrupts_and_keeps_the_wait() -> None:
    store = _store()
    _running(store)
    client = CountingClient()
    client.fail_at = {2: RateLimitedError(retry_after_seconds=30)}
    result = run_sent_review(
        REVIEW, [count_step(), echo_step()], make_deps(store, ai_client=client), never_cancelled
    )
    assert result.status is ReviewStatus.INTERRUPTED
    assert isinstance(result.error, RateLimitedError)
    assert result.error.retry_after_seconds == 30


def test_cancel_interrupts_with_the_cost_so_far() -> None:
    store = _store()
    _running(store)
    cancelled = {"value": False}

    def cancel() -> bool:
        return cancelled["value"]

    client = CountingClient()

    def on_call(number: int) -> None:
        cancelled["value"] = number == 1

    client.on_call = on_call
    result = run_sent_review(REVIEW, [echo_step()], make_deps(store, ai_client=client), cancel)
    assert result.status is ReviewStatus.INTERRUPTED
    assert isinstance(result.error, ReviewCancelled)
    assert result.cost is not None
    assert result.cost.known_usd == Decimal("0.0010")
    assert result.cost.unpriced_calls == 0


def test_project_error_fails_with_its_code() -> None:
    store = _store()
    _running(store)
    sink = RecordingSink()
    result = run_sent_review(
        REVIEW,
        [_raising_step(EmptyInputError())],
        make_deps(store, events=sink),
        never_cancelled,
    )
    assert result.status is ReviewStatus.FAILED
    events = [event for event in sink.events if isinstance(event, ReviewFailed)]
    assert [event.code for event in events] == ["empty_input"]


def test_other_error_fails_as_internal() -> None:
    store = _store()
    _running(store)
    sink = RecordingSink()
    result = run_sent_review(
        REVIEW,
        [_raising_step(RuntimeError(ERROR_CANARY))],
        make_deps(store, events=sink),
        never_cancelled,
    )
    assert result.status is ReviewStatus.FAILED
    events = [event for event in sink.events if isinstance(event, ReviewFailed)]
    assert [event.code for event in events] == ["internal"]
    assert ERROR_CANARY not in "\n".join(event_json(event) for event in sink.events)


def test_resume_after_interrupt_finishes() -> None:
    store = _store()
    _running(store)
    client = CountingClient()
    client.fail_at = {2: NoCreditError()}
    deps = make_deps(store, ai_client=client)
    first = run_sent_review(REVIEW, [echo_step()], deps, never_cancelled)
    assert first.status is ReviewStatus.INTERRUPTED
    store.set_status(REVIEW, ReviewStatus.RUNNING, NOW)
    second = CountingClient()
    result = run_sent_review(
        REVIEW,
        [echo_step()],
        dataclasses.replace(deps, ai_client=second),
        never_cancelled,
    )
    assert result.status is ReviewStatus.READY_TO_CHECK
    assert [request.messages[-1].text for request in second.requests] == [
        "Echo part 2.",
        "Echo part 3.",
    ]


def test_draft_review_is_refused() -> None:
    store = _store()
    with pytest.raises(ValueError, match="a sent review runs only while it is running"):
        run_sent_review(REVIEW, [count_step()], make_deps(store), never_cancelled)


def test_sweep_moves_running_reviews(tmp_path: Path) -> None:
    store = InMemoryReviewStore()
    for review_id in ("review-1", "review-2", "review-3"):
        store.create_review(make_row(review_id))
    later = NOW + timedelta(hours=1)
    for review_id in ("review-1", "review-2"):
        store.set_status(ReviewId(review_id), ReviewStatus.RUNNING, later)
    with EngineLock(tmp_path) as lock:
        assert sweep_running(store, lock) == (ReviewId("review-1"), ReviewId("review-2"))
    for review_id in ("review-1", "review-2"):
        row = store.load_review(ReviewId(review_id))
        assert row is not None and row.status is ReviewStatus.INTERRUPTED
        assert row.last_change == later
    third = store.load_review(ReviewId("review-3"))
    assert third is not None and third.status is ReviewStatus.DRAFT
    assert third.last_change == NOW


def test_sweep_needs_the_lock(tmp_path: Path) -> None:
    store = _store()
    lock = EngineLock(tmp_path)
    with pytest.raises(ValueError, match="the sweep needs the engine lock"):
        sweep_running(store, lock)


def test_unreadable_ai_records_give_no_cost() -> None:
    breaking = _BreakingStore()
    _store(breaking)
    _running(breaking)
    breaking.break_records = True
    sink = RecordingSink()
    result = run_sent_review(
        REVIEW,
        [echo_step()],
        make_deps(breaking, ai_client=CountingClient(), events=sink),
        never_cancelled,
    )
    assert result.status is ReviewStatus.FAILED
    assert isinstance(result.error, StorageCorruptError)
    assert result.cost is None
    last = sink.events[-1]
    assert isinstance(last, ReviewFailed)
    assert last.code == "storage_corrupt"
    assert last.known_usd is None
    assert last.unpriced_calls is None


def test_failed_status_write_after_a_good_run() -> None:
    breaking = _BreakingStore()
    _store(breaking)
    _running(breaking)
    breaking.break_status = True
    sink = RecordingSink()
    result = run_sent_review(
        REVIEW, [count_step()], make_deps(breaking, events=sink), never_cancelled
    )
    assert result.status is ReviewStatus.RUNNING
    assert isinstance(result.error, StorageCorruptError)
    last = sink.events[-1]
    assert isinstance(last, ReviewFailed)
    row = breaking.load_review(REVIEW)
    assert row is not None and row.status is ReviewStatus.RUNNING


def test_failed_status_write_replaces_the_run_error() -> None:
    breaking = _BreakingStore()
    _store(breaking)
    _running(breaking)
    breaking.break_status = True
    result = run_sent_review(
        REVIEW,
        [_raising_step(RuntimeError(ERROR_CANARY))],
        make_deps(breaking),
        never_cancelled,
    )
    assert isinstance(result.error, StorageCorruptError)


def test_last_event_that_fails_is_dropped() -> None:
    store = _store()
    _running(store)
    client = CountingClient()
    client.fail_at = {1: NoCreditError()}
    deps = make_deps(store, ai_client=client, events=_refusing(ReviewInterrupted))
    result = run_sent_review(REVIEW, [echo_step()], deps, never_cancelled)
    assert result.status is ReviewStatus.INTERRUPTED
    assert isinstance(result.error, NoCreditError)


def test_event_that_fails_during_the_run_fails_it() -> None:
    store = _store()
    _running(store)
    result = run_sent_review(
        REVIEW,
        [count_step()],
        make_deps(store, events=_refusing(object)),
        never_cancelled,
    )
    assert result.status is ReviewStatus.FAILED
    assert isinstance(result.error, BrokenPipeError)
