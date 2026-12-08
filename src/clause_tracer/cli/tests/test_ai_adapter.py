"""The adapter that sends a step's requests through its caller (S8-M4-T6)."""

import dataclasses
from collections.abc import Callable
from decimal import Decimal

import pytest

from clause_tracer.cli.ai_adapter import CallerAiClient
from clause_tracer.cli.runner import run_steps
from clause_tracer.cli.steps import CallSettings, StepCall, StepSpec
from clause_tracer.cli.tests.steps_for_tests import (
    NOW,
    CountingClient,
    echo_step,
    make_deps,
    make_row,
    never_cancelled,
)
from clause_tracer.core import (
    AiReply,
    AiRequest,
    ClauseId,
    InMemoryReviewStore,
    PrivacyMode,
    PromptMessage,
    RawKind,
    RawRecord,
    RecordId,
    ReviewId,
    Usage,
    Wording,
    WrittenBy,
)
from clause_tracer.core.tests.shapes_for_tests import EchoInputs

REVIEW = ReviewId("review-1")
PROMPT_HASH = "a" * 64


class RecordingCaller:
    """An AiCaller that records the requests and the attempts, and returns one reply."""

    def __init__(self, reply: AiReply) -> None:
        self.reply = reply
        self.requests: list[AiRequest] = []
        self.attempts: list[int] = []

    def call(self, build: Callable[[CallSettings], AiRequest], *, attempt: int) -> AiReply:
        self.attempts.append(attempt)
        self.requests.append(build(CallSettings(model="m1", privacy_mode=PrivacyMode.ON)))
        return self.reply


def _reply() -> AiReply:
    return AiReply(
        raw_body=b"{}",
        text="ok",
        model_used="m1",
        provider_used="test",
        usage=Usage(
            input_tokens=1,
            cached_input_tokens=0,
            output_tokens=1,
            cost_usd=Decimal(0),
        ),
        generation_id="gen-1",
    )


def _request() -> AiRequest:
    return AiRequest(
        step="probe",
        prompt_id="probe",
        prompt_version=1,
        inputs=EchoInputs(clause_id=ClauseId("1"), text="x"),
        messages=(PromptMessage(role="user", text="x"),),
        schema_id="probe",
        json_schema={"type": "object"},
        model="m1",
        privacy_mode=PrivacyMode.ON,
        max_tokens=64,
    )


def _store(*, privacy_mode: PrivacyMode = PrivacyMode.ON) -> InMemoryReviewStore:
    store = InMemoryReviewStore()
    store.create_review(make_row("review-1", privacy_mode=privacy_mode))
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-1"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.PASTED_TEXT,
            payload=b"Payment is due.",
            saved_at=NOW,
        )
    )
    return store


def test_the_adapter_sends_through_the_caller() -> None:
    reply = _reply()
    caller = RecordingCaller(reply)
    adapter = CallerAiClient(caller)
    request = _request()
    assert adapter.complete(request) is reply
    assert caller.requests == [request]


def test_the_adapter_counts_attempts_from_one() -> None:
    caller = RecordingCaller(_reply())
    adapter = CallerAiClient(caller)
    adapter.complete(_request())
    adapter.complete(_request())
    assert caller.attempts == [1, 2]


def test_a_step_with_a_prompt_hash_and_no_caller_raises() -> None:
    with pytest.raises(ValueError, match="AI caller"):
        CallerAiClient(None)


def test_the_runner_gives_the_step_the_same_settings_as_the_caller() -> None:
    store = _store(privacy_mode=PrivacyMode.OFF)
    seen: list[CallSettings | None] = []

    def run(call: StepCall) -> Wording:
        seen.append(call.settings)
        ai = call.ai
        if ai is None:
            raise TypeError("the probe step needs an AI caller")

        def build(settings: CallSettings) -> AiRequest:
            return AiRequest(
                step="probe",
                prompt_id="probe",
                prompt_version=1,
                inputs=EchoInputs(clause_id=ClauseId("1"), text="x"),
                messages=(PromptMessage(role="user", text="x"),),
                schema_id="probe",
                json_schema={"type": "object"},
                model=settings.model,
                privacy_mode=settings.privacy_mode,
                max_tokens=64,
            )

        reply = ai.call(build, attempt=1)
        return Wording(text=reply.text, written_by=WrittenBy.AI)

    step = StepSpec(
        name="probe",
        version=1,
        output_shape=Wording,
        output_many=False,
        prompt_hash=PROMPT_HASH,
        raw_inputs=(RawKind.PASTED_TEXT,),
        step_inputs=(),
        run=run,
    )
    run_steps(REVIEW, [step], make_deps(store, ai_client=CountingClient()), never_cancelled)
    record = store.load_records(REVIEW)[0]
    given = seen[0]
    assert given is not None
    assert given.model == record.request.model
    assert given.privacy_mode is record.request.privacy_mode


def test_a_repeated_request_is_answered_from_the_saved_record() -> None:
    store = _store()
    first = CountingClient()
    deps = make_deps(store, ai_client=first)
    run_steps(REVIEW, [echo_step()], deps, never_cancelled)
    assert len(first.requests) == 3
    second = CountingClient()
    run_steps(
        REVIEW,
        [echo_step(version=2)],
        dataclasses.replace(deps, ai_client=second),
        never_cancelled,
    )
    assert second.requests == []
