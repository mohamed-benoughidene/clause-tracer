"""The runner runs and saves steps (S6-M4-T11)."""

import dataclasses
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest

import clause_tracer.ingest
from clause_tracer.adapters.storage.codec import encode
from clause_tracer.cli.events import StepFinished, StepStarted
from clause_tracer.cli.pipeline import (
    NoDetector,
    anonymise_step,
    draft_steps,
    match_step,
    sent_text_step,
)
from clause_tracer.cli.runner import RETRY_MAX_TOKENS, run_steps
from clause_tracer.cli.spend_guard import SpendGuard, SpendLedger
from clause_tracer.cli.starter import load_starter
from clause_tracer.cli.steps import StepSpec
from clause_tracer.cli.tests.steps_for_tests import (
    NOW,
    TEXT,
    CountingClient,
    RecordingSink,
    RoutingAiClient,
    count_step,
    echo_step,
    make_deps,
    make_row,
    match_replies,
    never_cancelled,
    upper_step,
)
from clause_tracer.core import (
    AiClient,
    AiReply,
    AiRequest,
    CallFailed,
    InMemoryReviewStore,
    MatchOutcome,
    NetworkUnavailableError,
    RawKind,
    RawRecord,
    RecordId,
    ReviewCancelled,
    ReviewId,
    ReviewNotFoundError,
    ReviewStatus,
    SpendLimitReachedError,
    SpendLimits,
    Usage,
    Wording,
)
from clause_tracer.ingest import read_file

REVIEW = ReviewId("review-1")
CUT_BODY = b'{"choices": [{"finish_reason": "length", "message": {"content": "half"}}]}'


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


def _reply(
    *,
    raw_body: bytes = b"{}",
    text: str = "ok",
    cost: Decimal = Decimal("0.0010"),
) -> AiReply:
    return AiReply(
        raw_body=raw_body,
        text=text,
        model_used="m",
        provider_used="p",
        usage=Usage(input_tokens=10, cached_input_tokens=0, output_tokens=5, cost_usd=cost),
        generation_id="g",
    )


def _cut_reply(*, cost: Decimal = Decimal("0.0010")) -> AiReply:
    return _reply(raw_body=CUT_BODY, text="half", cost=cost)


class ScriptedClient:
    """An AiClient that returns one scripted outcome for each call, in order."""

    def __init__(self, *outcomes: AiReply | Exception) -> None:
        self._outcomes = list(outcomes)
        self.requests: list[AiRequest] = []

    def complete(self, request: AiRequest) -> AiReply:
        self.requests.append(request)
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class HookedClient:
    """An inner AI client that calls the spend guard's hook before each try."""

    def __init__(self, hook: Callable[[], None], *replies: AiReply) -> None:
        self._hook = hook
        self._replies = list(replies)
        self.tries = 0

    def complete(self, request: AiRequest) -> AiReply:
        self._hook()
        self.tries += 1
        return self._replies.pop(0)


def test_cut_off_reply_is_asked_again_with_the_larger_limit() -> None:
    store = _store()
    client = ScriptedClient(_cut_reply(), _reply(text="good"))
    run_steps(REVIEW, [echo_step(parts=1)], make_deps(store, ai_client=client), never_cancelled)
    assert len(client.requests) == 2
    first, second = client.requests
    assert first.max_tokens == 64
    assert second.max_tokens == RETRY_MAX_TOKENS
    assert second.messages == first.messages
    records = store.load_records(REVIEW)
    assert len(records) == 2
    assert [record.attempt for record in records] == [1, 1]


def test_second_cut_off_reply_is_returned_as_it_is() -> None:
    store = _store()
    client = ScriptedClient(_cut_reply(), _cut_reply(), _reply(text="third"))
    outputs = run_steps(
        REVIEW, [echo_step(parts=1)], make_deps(store, ai_client=client), never_cancelled
    )
    assert len(client.requests) == 2
    words = outputs["echo"]
    assert isinstance(words, tuple)
    assert [item.text for item in words if isinstance(item, Wording)] == ["half"]


def test_resume_does_not_call_again_for_a_saved_cut_off_pair() -> None:
    store = _store()
    deps = make_deps(store, ai_client=ScriptedClient(_cut_reply(), _cut_reply()))
    run_steps(REVIEW, [echo_step(parts=1)], deps, never_cancelled)
    assert len(store.load_records(REVIEW)) == 2
    second = ScriptedClient()
    run_steps(
        REVIEW, [echo_step(parts=1)], dataclasses.replace(deps, ai_client=second), never_cancelled
    )
    assert second.requests == []


def test_normal_reply_makes_one_call() -> None:
    store = _store()
    client = ScriptedClient(_reply(text="good"))
    run_steps(REVIEW, [echo_step(parts=1)], make_deps(store, ai_client=client), never_cancelled)
    assert len(client.requests) == 1
    assert client.requests[0].max_tokens == 64


def test_old_record_without_a_stop_reason_is_not_asked_again() -> None:
    store = _store()
    deps = make_deps(
        store, ai_client=ScriptedClient(_reply(raw_body=b"{}"), NetworkUnavailableError())
    )
    with pytest.raises(NetworkUnavailableError):
        run_steps(REVIEW, [echo_step(parts=2)], deps, never_cancelled)
    second = ScriptedClient(_reply(text="second"))
    run_steps(
        REVIEW, [echo_step(parts=2)], dataclasses.replace(deps, ai_client=second), never_cancelled
    )
    assert [request.messages[-1].text for request in second.requests] == ["Echo part 2."]


def test_second_try_that_raises_saves_an_error_record_and_asks_no_third_time() -> None:
    store = _store()
    client = ScriptedClient(_cut_reply(), NetworkUnavailableError(), _reply(text="third"))
    with pytest.raises(NetworkUnavailableError):
        run_steps(REVIEW, [echo_step(parts=1)], make_deps(store, ai_client=client), never_cancelled)
    assert len(client.requests) == 2
    records = store.load_records(REVIEW)
    assert len(records) == 2
    assert records[1].reply is None
    assert records[1].error_code == "network_unavailable"


def test_spend_limit_before_the_second_try_raises_spend_limit_reached(tmp_path: Path) -> None:
    ledger = SpendLedger(tmp_path / "spend.json")
    made: list[HookedClient] = []

    def make(hook: Callable[[], None], on_cost: Callable[[Decimal], None]) -> AiClient:
        made.append(HookedClient(hook, _cut_reply(cost=Decimal("0.02")), _reply()))
        return made[0]

    limits = SpendLimits(run_usd=Decimal("0.02"), total_usd=Decimal("4.75"))
    guard = SpendGuard(make, ledger, limits)
    with pytest.raises(SpendLimitReachedError):
        run_steps(
            REVIEW, [echo_step(parts=1)], make_deps(_store(), ai_client=guard), never_cancelled
        )
    assert made[0].tries == 1


def test_resume_after_a_saved_first_cut_record_makes_exactly_one_call() -> None:
    store = _store()
    deps = make_deps(store, ai_client=ScriptedClient(_cut_reply(), NetworkUnavailableError()))
    with pytest.raises(NetworkUnavailableError):
        run_steps(REVIEW, [echo_step(parts=1)], deps, never_cancelled)
    second = ScriptedClient(_reply(text="good"))
    run_steps(
        REVIEW, [echo_step(parts=1)], dataclasses.replace(deps, ai_client=second), never_cancelled
    )
    assert len(second.requests) == 1
    assert second.requests[0].max_tokens == RETRY_MAX_TOKENS


def test_match_group_cut_twice_ends_unsure_with_model_reply_invalid() -> None:
    store = _store()
    contract = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-contract"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.SOURCE_FILE,
            payload=contract.read_bytes(),
            saved_at=NOW,
        )
    )
    source_name = "developer-agreement.txt"
    draft = draft_steps(source_name=source_name, reader=read_file, detector=NoDetector())
    deps = make_deps(store)
    outputs = run_steps(REVIEW, draft, deps, never_cancelled)
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-confirmed"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.CONFIRMED_PLACEHOLDERS,
            payload=encode(outputs["group"]),
            saved_at=NOW,
        )
    )
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-snapshot"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.PLAYBOOK_SNAPSHOT,
            payload=encode(load_starter()),
            saved_at=NOW,
        )
    )

    clauses = outputs["split"]
    assert isinstance(clauses, tuple)
    batches = (len(clauses) + 14) // 15
    base = match_replies()
    script = [
        *(_reply(text=text) for text in base["match_position"][:11]),
        _cut_reply(),
        _cut_reply(),
        _reply(text='{"clauses": ['),
        *(_reply(text=text) for text in base["match_clause"][: batches - 1]),
        *(_reply(text=text) for text in base["match_pair"]),
    ]
    client = RoutingAiClient(match=ScriptedClient(*script), other=CountingClient())
    sent = [*draft, anonymise_step(), sent_text_step(), match_step()]
    outputs = run_steps(REVIEW, sent, dataclasses.replace(deps, ai_client=client), never_cancelled)

    outcome = outputs["match"]
    assert isinstance(outcome, MatchOutcome)
    failed = [item.result for item in outcome.matches if isinstance(item.result, CallFailed)]
    assert failed
    assert failed[0].code == "model_reply_invalid"


def test_both_tries_of_a_cut_off_call_are_counted(tmp_path: Path) -> None:
    ledger = SpendLedger(tmp_path / "spend.json")
    made: list[HookedClient] = []

    def make(hook: Callable[[], None], on_cost: Callable[[Decimal], None]) -> AiClient:
        made.append(
            HookedClient(hook, _cut_reply(cost=Decimal("0.01")), _reply(cost=Decimal("0.02")))
        )
        return made[0]

    limits = SpendLimits(run_usd=Decimal("1.00"), total_usd=Decimal("4.75"))
    guard = SpendGuard(make, ledger, limits)
    run_steps(REVIEW, [echo_step(parts=1)], make_deps(_store(), ai_client=guard), never_cancelled)
    assert guard.run_spent == Decimal("0.03")
