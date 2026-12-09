"""Test-only steps and deps for the runner tests (S6-M4-T11 to T13)."""

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal

from clause_tracer.cli.events import Event, EventSink
from clause_tracer.cli.runner import RunDeps
from clause_tracer.cli.settings_file import fixed_settings
from clause_tracer.cli.steps import CallSettings, StepCall, StepSpec
from clause_tracer.core import (
    AiClient,
    AiReply,
    AiRequest,
    ClauseId,
    Clock,
    FixedClock,
    ModelServiceError,
    PlaybookId,
    PrivacyMode,
    PromptMessage,
    RawKind,
    RecordId,
    ReviewId,
    ReviewRow,
    ReviewStatus,
    ReviewStore,
    Settings,
    Usage,
    Wording,
    WrittenBy,
)
from clause_tracer.core.tests.shapes_for_tests import EchoInputs

NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC)
TEXT = b"Payment is due in 30 days."
ECHO_PROMPT_HASH = hashlib.sha256(b"echo prompt v1").hexdigest()


def make_row(
    review_id: str,
    *,
    name: str = "Sample review",
    status: ReviewStatus = ReviewStatus.DRAFT,
    privacy_mode: PrivacyMode = PrivacyMode.ON,
) -> ReviewRow:
    """One review row, as the milestone 1 builder makes it."""

    return ReviewRow(
        review_id=ReviewId(review_id),
        schema_version=1,
        name=name,
        status=status,
        playbook_id=PlaybookId("playbook-1"),
        privacy_mode=privacy_mode,
        created_at=NOW,
        last_change=NOW,
    )


class RecordingSink:
    """An EventSink that keeps every event in a list."""

    def __init__(self) -> None:
        self.events: list[Event] = []

    def __call__(self, event: Event) -> None:
        self.events.append(event)


def make_deps(
    store: ReviewStore,
    *,
    ai_client: AiClient | None = None,
    settings: Settings | None = None,
    events: EventSink | None = None,
    clock: Clock | None = None,
) -> RunDeps:
    """The runner's dependencies, with fakes and new record ids from a counter."""

    counter = iter(range(1, 1_000_000))

    def next_record_id() -> RecordId:
        return RecordId(f"rec-{next(counter)}")

    chosen = settings or Settings(
        default_model="m1",
        step_models=(),
        private_mode_default=True,
        send_why_notes=False,
        auto_delete_days=30,
        data_dir="unused",
        log_level="info",
    )
    return RunDeps(
        store=store,
        clock=clock or FixedClock(NOW),
        events=events or RecordingSink(),
        get_settings=fixed_settings(chosen),
        ai_client=ai_client,
        new_record_id=next_record_id,
    )


def count_step(*, version: int = 1, runs: list[str] | None = None) -> StepSpec:
    """A code step that counts the bytes of every pasted text and keeps the count."""

    def run(call: StepCall) -> Wording:
        if runs is not None:
            runs.append("count")
        total = sum(len(payload) for payload in call.raw[RawKind.PASTED_TEXT])
        return Wording(text=str(total), written_by=WrittenBy.CODE)

    return StepSpec(
        name="count",
        version=version,
        output_shape=Wording,
        output_many=False,
        prompt_hash=None,
        raw_inputs=(RawKind.PASTED_TEXT,),
        step_inputs=(),
        run=run,
    )


def upper_step(*, runs: list[str] | None = None) -> StepSpec:
    """A code step that reads the count step and adds an exclamation mark."""

    def run(call: StepCall) -> Wording:
        if runs is not None:
            runs.append("upper")
        count = call.outputs["count"]
        if not isinstance(count, Wording):
            raise TypeError("the count step did not return a wording")
        return Wording(text=count.text + "!", written_by=WrittenBy.CODE)

    return StepSpec(
        name="upper",
        version=1,
        output_shape=Wording,
        output_many=False,
        prompt_hash=None,
        raw_inputs=(),
        step_inputs=("count",),
        run=run,
    )


def echo_step(*, parts: int = 3, version: int = 1) -> StepSpec:
    """A stand-in AI step: one call per part, and the reply's text is the wording."""

    def run(call: StepCall) -> tuple[Wording, ...]:
        ai = call.ai
        if ai is None:
            raise TypeError("the echo step needs an AI caller")
        replies: list[Wording] = []
        for part in range(1, parts + 1):

            def build(settings: CallSettings, number: int = part) -> AiRequest:
                return AiRequest(
                    step="echo",
                    prompt_id="echo",
                    prompt_version=1,
                    inputs=EchoInputs(clause_id=ClauseId(str(number)), text=f"Part {number}."),
                    messages=(PromptMessage(role="user", text=f"Echo part {number}."),),
                    schema_id="echo-reply",
                    json_schema={"type": "object"},
                    model=settings.model,
                    privacy_mode=settings.privacy_mode,
                    max_tokens=64,
                )

            reply = ai.call(build, attempt=1)
            replies.append(Wording(text=reply.text, written_by=WrittenBy.AI))
        return tuple(replies)

    return StepSpec(
        name="echo",
        version=version,
        output_shape=Wording,
        output_many=True,
        prompt_hash=ECHO_PROMPT_HASH,
        raw_inputs=(RawKind.PASTED_TEXT,),
        step_inputs=(),
        run=run,
    )


def judge_step() -> StepSpec:
    """A stand-in AI step: it reads the count step and makes one call on it."""

    def run(call: StepCall) -> Wording:
        ai = call.ai
        if ai is None:
            raise TypeError("the judge step needs an AI caller")
        count = call.outputs["count"]
        if not isinstance(count, Wording):
            raise TypeError("the count step did not return a wording")

        def build(settings: CallSettings) -> AiRequest:
            return AiRequest(
                step="judge",
                prompt_id="judge",
                prompt_version=1,
                inputs=EchoInputs(clause_id=ClauseId("1"), text=count.text),
                messages=(PromptMessage(role="user", text=f"Judge {count.text}."),),
                schema_id="echo-reply",
                json_schema={"type": "object"},
                model=settings.model,
                privacy_mode=settings.privacy_mode,
                max_tokens=64,
            )

        reply = ai.call(build, attempt=1)
        return Wording(text=reply.text, written_by=WrittenBy.AI)

    return StepSpec(
        name="judge",
        version=1,
        output_shape=Wording,
        output_many=False,
        prompt_hash=hashlib.sha256(b"judge prompt v1").hexdigest(),
        raw_inputs=(),
        step_inputs=("count",),
        run=run,
    )


class RoutingAiClient:
    """An AiClient that sends each prompt group to its own client.

    The match prompts go to `match`, the extract and governing-law prompts to
    `extract` (or to `other` when it is not given), and every other prompt to
    `other`.
    """

    def __init__(
        self,
        *,
        match: AiClient,
        other: AiClient,
        extract: AiClient | None = None,
        judge: AiClient | None = None,
        text: AiClient | None = None,
        types: AiClient | None = None,
    ) -> None:
        self._match = match
        self._other = other
        self._extract = extract if extract is not None else other
        self._judge = judge if judge is not None else other
        self._text = text if text is not None else other
        self._types = types if types is not None else other

    def complete(self, request: AiRequest) -> AiReply:
        if request.step.startswith("match_"):
            return self._match.complete(request)
        if request.step in ("extract", "governing_law"):
            return self._extract.complete(request)
        if request.step == "judge":
            return self._judge.complete(request)
        if request.step in ("words_text", "vague_text"):
            return self._text.complete(request)
        if request.step == "clause_type":
            return self._types.complete(request)
        return self._other.complete(request)


def match_replies(
    *, positions: int = 20, batches: int = 20, pairs: int = 200
) -> dict[str, list[str]]:
    """Replies for a match step that a test does not check, with every pair confirmed."""

    return {
        "match_position": ['{"clause_ids": []}'] * positions,
        "match_clause": ['{"clauses": []}'] * batches,
        "match_pair": ['{"answer": true}'] * pairs,
    }


def extract_replies(*, calls: int = 50) -> dict[str, list[str]]:
    """Replies for an extract step that a test does not check: no value, no law."""

    return {
        "extract": ['{"values": []}'] * calls,
        "governing_law": ['{"place": null, "quote": null, "clause_id": null}'] * calls,
    }


def judge_replies(*, calls: int = 50) -> dict[str, list[str]]:
    """Replies for a judge step that a test does not check: no judgement."""

    return {"judge": ['{"items": []}'] * calls}


def text_replies(*, calls: int = 200) -> dict[str, list[str]]:
    """Replies for a text step that a test does not check: the template is used.

    The words reason has no anchor, so the scans refuse it twice and the
    builder falls back to the template. The vague reply passes.
    """

    words = (
        '{"reason": "The wording gives a value.", "reading_1": "One reading.",'
        ' "reading_2": "Another reading.", "question": "Can you confirm?"}'
    )
    vague = (
        '{"reading_1": "One reading.", "reading_2": "Another reading.",'
        ' "question": "Can you confirm?"}'
    )
    return {"words_text": [words] * calls, "vague_text": [vague] * calls}


def types_replies(*, calls: int = 50) -> dict[str, list[str]]:
    """Replies for a types step that a test does not check: no type."""

    return {"clause_type": ['{"items": []}'] * calls}


class CountingClient:
    """An AiClient fake that counts calls and can fail a chosen one."""

    def __init__(self) -> None:
        self.requests: list[AiRequest] = []
        self.fail_at: dict[int, ModelServiceError] = {}
        self.on_call: Callable[[int], None] | None = None

    def complete(self, request: AiRequest) -> AiReply:
        self.requests.append(request)
        number = len(self.requests)
        if self.on_call is not None:
            self.on_call(number)
        if number in self.fail_at:
            raise self.fail_at[number]
        return AiReply(
            raw_body=b"{}",
            text=request.messages[-1].text,
            model_used=request.model,
            provider_used="test",
            usage=Usage(
                input_tokens=10,
                cached_input_tokens=0,
                output_tokens=5,
                cost_usd=Decimal("0.0010"),
            ),
            generation_id=f"gen-{number}",
        )


def never_cancelled() -> bool:
    """A cancel check that stays false."""

    return False
