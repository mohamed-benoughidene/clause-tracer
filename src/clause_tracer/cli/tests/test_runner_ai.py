"""The AI call and the stand-in AI step (S6-M4-T12)."""

import dataclasses
from decimal import Decimal

import pytest

from clause_tracer.cli.events import CallFinished, StepFinished
from clause_tracer.cli.runner import run_steps, step_ai_caller
from clause_tracer.cli.steps import CallSettings, StepCall, StepSpec
from clause_tracer.cli.tests.steps_for_tests import (
    ECHO_PROMPT_HASH,
    NOW,
    TEXT,
    CountingClient,
    RecordingSink,
    count_step,
    echo_step,
    judge_step,
    make_deps,
    make_row,
    never_cancelled,
)
from clause_tracer.core import (
    AiRequest,
    ClauseId,
    InMemoryReviewStore,
    NetworkUnavailableError,
    NoPrivateModelError,
    PrivacyMode,
    PromptMessage,
    RawKind,
    RawRecord,
    RecordId,
    ReviewCancelled,
    ReviewId,
    Settings,
    Wording,
    WrittenBy,
)
from clause_tracer.core.tests.shapes_for_tests import EchoInputs

REVIEW = ReviewId("review-1")


def _store(*, privacy_mode: PrivacyMode = PrivacyMode.ON) -> InMemoryReviewStore:
    store = InMemoryReviewStore()
    store.create_review(make_row("review-1", privacy_mode=privacy_mode))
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


def _settings(model: str) -> Settings:
    return Settings(
        default_model=model,
        step_models=(),
        private_mode_default=True,
        send_why_notes=False,
        auto_delete_days=30,
        data_dir="unused",
        log_level="info",
    )


def test_one_record_and_event_per_call() -> None:
    store = _store()
    client = CountingClient()
    sink = RecordingSink()
    outputs = run_steps(
        REVIEW, [echo_step()], make_deps(store, ai_client=client, events=sink), never_cancelled
    )
    assert len(store.load_records(REVIEW)) == 3
    calls = [event for event in sink.events if isinstance(event, CallFinished)]
    assert len(calls) == 3
    assert [event.attempt for event in calls] == [1, 1, 1]
    assert [event.cost_usd for event in calls] == [Decimal("0.0010")] * 3
    words = outputs["echo"]
    assert isinstance(words, tuple)
    assert [item.text for item in words if isinstance(item, Wording)] == [
        "Echo part 1.",
        "Echo part 2.",
        "Echo part 3.",
    ]


def test_resume_pays_for_no_call_twice() -> None:
    store = _store()
    client = CountingClient()
    client.fail_at = {3: NetworkUnavailableError()}
    deps = make_deps(store, ai_client=client)
    with pytest.raises(NetworkUnavailableError):
        run_steps(REVIEW, [echo_step()], deps, never_cancelled)
    records = store.load_records(REVIEW)
    assert [record.reply is not None for record in records] == [True, True, False]
    assert records[2].error_code == "network_unavailable"
    second = CountingClient()
    run_steps(REVIEW, [echo_step()], dataclasses.replace(deps, ai_client=second), never_cancelled)
    assert [request.messages[-1].text for request in second.requests] == ["Echo part 3."]


def test_failed_call_is_saved_before_the_error() -> None:
    store = _store()
    client = CountingClient()
    client.fail_at = {2: NetworkUnavailableError()}
    with pytest.raises(NetworkUnavailableError):
        run_steps(REVIEW, [echo_step()], make_deps(store, ai_client=client), never_cancelled)
    records = store.load_records(REVIEW)
    assert len(records) == 2
    assert records[0].reply is not None
    assert records[1].reply is None
    assert records[1].error_code == "network_unavailable"


def test_cancel_between_calls() -> None:
    store = _store()
    cancelled = {"value": False}

    def cancel() -> bool:
        return cancelled["value"]

    client = CountingClient()

    def on_call(number: int) -> None:
        cancelled["value"] = number == 1

    client.on_call = on_call
    deps = make_deps(store, ai_client=client)
    with pytest.raises(ReviewCancelled):
        run_steps(REVIEW, [echo_step()], deps, cancel)
    assert len(client.requests) == 1
    cancelled["value"] = False
    second = CountingClient()
    run_steps(REVIEW, [echo_step()], dataclasses.replace(deps, ai_client=second), cancel)
    assert [request.messages[-1].text for request in second.requests] == [
        "Echo part 2.",
        "Echo part 3.",
    ]


def test_settings_are_read_before_each_call() -> None:
    store = _store()
    client = CountingClient()
    models = iter(["m0", "m1", "m2", "m3"])
    seen: list[str] = []

    def getter() -> Settings:
        model = next(models)
        seen.append(model)
        return _settings(model)

    deps = dataclasses.replace(make_deps(store, ai_client=client), get_settings=getter)
    run_steps(REVIEW, [echo_step()], deps, never_cancelled)
    assert [request.model for request in client.requests] == ["m1", "m2", "m3"]
    assert seen == ["m0", "m1", "m2", "m3"]


def test_privacy_mode_comes_from_the_review() -> None:
    store = _store(privacy_mode=PrivacyMode.OFF)
    client = CountingClient()
    run_steps(REVIEW, [echo_step()], make_deps(store, ai_client=client), never_cancelled)
    assert {request.privacy_mode for request in client.requests} == {PrivacyMode.OFF}


def test_finished_ai_step_is_kept_after_a_model_change() -> None:
    store = _store()
    first = CountingClient()
    deps = make_deps(store, ai_client=first)
    run_steps(REVIEW, [echo_step()], deps, never_cancelled)
    assert len(first.requests) == 3
    second = CountingClient()
    sink = RecordingSink()
    run_steps(
        REVIEW,
        [echo_step()],
        dataclasses.replace(
            deps, ai_client=second, get_settings=lambda: _settings("m2"), events=sink
        ),
        never_cancelled,
    )
    assert second.requests == []
    finished = [event for event in sink.events if isinstance(event, StepFinished)]
    assert [event.from_store for event in finished] == [True]


def _echo_request(text: str, settings: CallSettings) -> AiRequest:
    return AiRequest(
        step="echo",
        prompt_id="echo",
        prompt_version=1,
        inputs=EchoInputs(clause_id=ClauseId("1"), text=text),
        messages=(PromptMessage(role="user", text=text),),
        schema_id="echo-reply",
        json_schema={"type": "object"},
        model=settings.model,
        privacy_mode=settings.privacy_mode,
        max_tokens=64,
    )


def test_a_finished_call_is_not_sent_again_after_the_mode_changes() -> None:
    store = _store()
    client = CountingClient()
    client.fail_at = {3: NoPrivateModelError()}
    deps = make_deps(store, ai_client=client)
    with pytest.raises(NoPrivateModelError):
        run_steps(REVIEW, [echo_step()], deps, never_cancelled)
    store.set_privacy_mode(REVIEW, PrivacyMode.OFF, NOW)
    second = CountingClient()
    run_steps(REVIEW, [echo_step()], dataclasses.replace(deps, ai_client=second), never_cancelled)
    assert [request.messages[-1].text for request in second.requests] == ["Echo part 3."]
    assert {request.privacy_mode for request in second.requests} == {PrivacyMode.OFF}
    kept = store.load_records(REVIEW)[:2]
    assert [record.request.privacy_mode for record in kept] == [PrivacyMode.ON, PrivacyMode.ON]


def test_a_request_with_other_text_is_still_sent_after_the_mode_changes() -> None:
    store = _store()
    client = CountingClient()
    deps = make_deps(store, ai_client=client)
    first = step_ai_caller(review_id=REVIEW, step="echo", deps=deps, cancel=never_cancelled)
    first.call(lambda settings: _echo_request("Echo part 1.", settings), attempt=1)
    store.set_privacy_mode(REVIEW, PrivacyMode.OFF, NOW)
    second = CountingClient()
    later = step_ai_caller(
        review_id=REVIEW,
        step="echo",
        deps=dataclasses.replace(deps, ai_client=second),
        cancel=never_cancelled,
    )
    later.call(lambda settings: _echo_request("Echo part 1.", settings), attempt=1)
    assert second.requests == []
    later.call(lambda settings: _echo_request("Another text.", settings), attempt=1)
    assert [request.messages[-1].text for request in second.requests] == ["Another text."]
    assert [request.privacy_mode for request in second.requests] == [PrivacyMode.OFF]


def test_a_recheck_call_is_saved_under_its_own_name() -> None:
    store = _store()
    client = CountingClient()
    deps = make_deps(store, ai_client=client)
    caller = step_ai_caller(
        review_id=REVIEW,
        step="echo",
        deps=deps,
        cancel=never_cancelled,
        saved_as="recheck_echo",
    )
    caller.call(lambda settings: _echo_request("Echo part 1.", settings), attempt=1)
    records = store.load_records(REVIEW)
    assert [record.step for record in records] == ["recheck_echo"]
    assert [record.request.step for record in records] == ["echo"]


def _save_second_text(store: InMemoryReviewStore) -> None:
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-2"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.PASTED_TEXT,
            payload=b"Second text.",
            saved_at=NOW,
        )
    )


def test_old_answer_is_not_kept_after_an_interrupted_run() -> None:
    store = _store()
    steps = [count_step(), judge_step()]
    deps = make_deps(store, ai_client=CountingClient())
    run_steps(REVIEW, steps, deps, never_cancelled)
    _save_second_text(store)
    broken = CountingClient()
    broken.fail_at = {1: NetworkUnavailableError()}
    with pytest.raises(NetworkUnavailableError):
        run_steps(REVIEW, steps, dataclasses.replace(deps, ai_client=broken), never_cancelled)
    third = CountingClient()
    outputs = run_steps(REVIEW, steps, dataclasses.replace(deps, ai_client=third), never_cancelled)
    assert len(third.requests) == 1
    assert third.requests[0].messages[-1].text == "Judge 38."
    judged = outputs["judge"]
    assert isinstance(judged, Wording)
    assert judged.text == "Judge 38."


def test_ai_step_is_kept_when_an_earlier_step_gives_the_same_output() -> None:
    store = _store()
    deps = make_deps(store, ai_client=CountingClient())
    run_steps(REVIEW, [count_step(), judge_step()], deps, never_cancelled)
    second = CountingClient()
    sink = RecordingSink()
    run_steps(
        REVIEW,
        [count_step(version=2), judge_step()],
        dataclasses.replace(
            deps, ai_client=second, get_settings=lambda: _settings("m2"), events=sink
        ),
        never_cancelled,
    )
    assert second.requests == []
    finished = [event for event in sink.events if isinstance(event, StepFinished)]
    assert [event.from_store for event in finished] == [False, True]


def test_ai_step_runs_again_when_its_raw_input_changes() -> None:
    store = _store()
    deps = make_deps(store, ai_client=CountingClient())
    run_steps(REVIEW, [echo_step()], deps, never_cancelled)
    _save_second_text(store)
    second = CountingClient()
    sink = RecordingSink()
    run_steps(
        REVIEW,
        [echo_step()],
        dataclasses.replace(deps, ai_client=second, events=sink),
        never_cancelled,
    )
    assert second.requests == []
    finished = [event for event in sink.events if isinstance(event, StepFinished)]
    assert [event.from_store for event in finished] == [False]


def test_step_is_kept_after_the_settings_changed_during_it() -> None:
    store = _store()
    models = iter(["m0", "m1", "m2", "m3"])
    first = dataclasses.replace(
        make_deps(store, ai_client=CountingClient()),
        get_settings=lambda: _settings(next(models)),
    )
    run_steps(REVIEW, [echo_step()], first, never_cancelled)
    second = CountingClient()
    sink = RecordingSink()
    run_steps(
        REVIEW,
        [echo_step()],
        dataclasses.replace(
            first, ai_client=second, get_settings=lambda: _settings("m9"), events=sink
        ),
        never_cancelled,
    )
    assert second.requests == []
    finished = [event for event in sink.events if isinstance(event, StepFinished)]
    assert [event.from_store for event in finished] == [True]


def test_unfinished_step_after_a_model_change_sends_its_calls_again() -> None:
    store = _store()
    first = CountingClient()
    first.fail_at = {3: NetworkUnavailableError()}
    deps = make_deps(store, ai_client=first)
    with pytest.raises(NetworkUnavailableError):
        run_steps(REVIEW, [echo_step()], deps, never_cancelled)
    second = CountingClient()
    run_steps(
        REVIEW,
        [echo_step()],
        dataclasses.replace(deps, ai_client=second, get_settings=lambda: _settings("m2")),
        never_cancelled,
    )
    assert len(second.requests) == 3
    assert {request.model for request in second.requests} == {"m2"}


def test_a_new_version_runs_the_ai_step_again() -> None:
    store = _store()
    first = CountingClient()
    deps = make_deps(store, ai_client=first)
    run_steps(REVIEW, [echo_step()], deps, never_cancelled)
    assert len(first.requests) == 3
    second = CountingClient()
    sink = RecordingSink()
    run_steps(
        REVIEW,
        [echo_step(version=2)],
        dataclasses.replace(deps, ai_client=second, events=sink),
        never_cancelled,
    )
    assert second.requests == []
    finished = [event for event in sink.events if isinstance(event, StepFinished)]
    assert [event.from_store for event in finished] == [False]
    latest = store.load_latest_derived(REVIEW, "echo")
    assert latest is not None
    assert latest.step_version == 2


def test_request_must_match_its_settings() -> None:
    store = _store()

    def bad_build(settings: CallSettings) -> AiRequest:
        return AiRequest(
            step="echo",
            prompt_id="echo",
            prompt_version=1,
            inputs=EchoInputs(clause_id=ClauseId("1"), text="Part 1."),
            messages=(PromptMessage(role="user", text="Echo part 1."),),
            schema_id="echo-reply",
            json_schema={"type": "object"},
            model="other",
            privacy_mode=settings.privacy_mode,
            max_tokens=64,
        )

    def run(call: StepCall) -> object:
        ai = call.ai
        if ai is None:
            raise TypeError("the echo step needs an AI caller")
        return ai.call(bad_build, attempt=1)

    step = StepSpec(
        name="echo",
        version=1,
        output_shape=Wording,
        output_many=True,
        prompt_hash=ECHO_PROMPT_HASH,
        raw_inputs=(RawKind.PASTED_TEXT,),
        step_inputs=(),
        run=run,
    )
    with pytest.raises(ValueError, match="the request does not match its step and settings"):
        run_steps(REVIEW, [step], make_deps(store, ai_client=CountingClient()), never_cancelled)


def test_records_name_model_privacy_and_provider() -> None:
    store = _store(privacy_mode=PrivacyMode.OFF)
    run_steps(REVIEW, [echo_step()], make_deps(store, ai_client=CountingClient()), never_cancelled)
    for record in store.load_records(REVIEW):
        assert record.request.model == "m1"
        assert record.request.privacy_mode is PrivacyMode.OFF
        assert record.reply is not None
        assert record.reply.provider_used == "test"


def _prompt_step(
    *,
    prompt_steps: tuple[str, ...] = (),
    request_step: str = "probe",
) -> StepSpec:
    """An AI step whose request names `request_step`."""

    def run(call: StepCall) -> Wording:
        ai = call.ai
        if ai is None:
            raise TypeError("the probe step needs an AI caller")

        def build(settings: CallSettings) -> AiRequest:
            return AiRequest(
                step=request_step,
                prompt_id=request_step,
                prompt_version=1,
                inputs=EchoInputs(clause_id=ClauseId("1"), text="x"),
                messages=(PromptMessage(role="user", text="Probe."),),
                schema_id="probe-reply",
                json_schema={"type": "object"},
                model=settings.model,
                privacy_mode=settings.privacy_mode,
                max_tokens=64,
            )

        reply = ai.call(build, attempt=1)
        return Wording(text=reply.text, written_by=WrittenBy.AI)

    return StepSpec(
        name="probe",
        version=1,
        output_shape=Wording,
        output_many=False,
        prompt_hash=ECHO_PROMPT_HASH,
        raw_inputs=(RawKind.PASTED_TEXT,),
        step_inputs=(),
        run=run,
        prompt_steps=prompt_steps,
    )


def test_a_listed_prompt_step_is_accepted() -> None:
    store = _store()
    outputs = run_steps(
        REVIEW,
        [_prompt_step(prompt_steps=("other",), request_step="other")],
        make_deps(store, ai_client=CountingClient()),
        never_cancelled,
    )
    assert isinstance(outputs["probe"], Wording)


def test_an_unlisted_prompt_step_is_refused() -> None:
    store = _store()
    with pytest.raises(ValueError, match="the request does not match its step and settings"):
        run_steps(
            REVIEW,
            [_prompt_step(prompt_steps=("other",), request_step="third")],
            make_deps(store, ai_client=CountingClient()),
            never_cancelled,
        )


def test_empty_prompt_steps_means_the_step_name() -> None:
    store = _store()
    outputs = run_steps(
        REVIEW,
        [_prompt_step(request_step="probe")],
        make_deps(store, ai_client=CountingClient()),
        never_cancelled,
    )
    assert isinstance(outputs["probe"], Wording)
