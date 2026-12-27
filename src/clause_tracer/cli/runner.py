"""The hand-written runner (S6-M4-T11; ADR 0005, system design 7).

The runner works per review, keeps no module-level state, and finds a
finished step by its cache key before it runs anything again.
"""

import contextlib
import dataclasses
from collections.abc import Callable, Mapping, Sequence
from types import MappingProxyType
from typing import Any, Final

from clause_tracer.adapters.openrouter import reply_is_cut_off
from clause_tracer.adapters.storage.codec import decode, encode
from clause_tracer.cli.engine_lock import EngineLock
from clause_tracer.cli.events import (
    CallFinished,
    Event,
    EventSink,
    ReviewFailed,
    ReviewInterrupted,
    StepFinished,
    StepStarted,
)
from clause_tracer.cli.practice import refuse_practice
from clause_tracer.cli.settings_file import SettingsGetter
from clause_tracer.cli.steps import (
    AiCaller,
    CallSettings,
    StepCall,
    StepSpec,
    cache_key,
    input_hashes,
    input_key,
    model_for,
)
from clause_tracer.core import (
    AiClient,
    AiRecord,
    AiReply,
    AiRequest,
    CancelCheck,
    ClauseTracerError,
    Clock,
    CostTotal,
    DerivedRecord,
    ModelServiceError,
    PrivacyMode,
    RawKind,
    RecordId,
    ReviewCancelled,
    ReviewId,
    ReviewNotFoundError,
    ReviewStatus,
    ReviewStore,
    request_sha256,
    total_cost,
)

RETRY_MAX_TOKENS: Final[int] = 4000  # the owner's choice (stage 10 question 14)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RunDeps:
    """What a run needs from its caller."""

    store: ReviewStore
    clock: Clock
    events: EventSink
    get_settings: SettingsGetter
    ai_client: AiClient | None
    new_record_id: Callable[[], RecordId]


def _call_settings(deps: RunDeps, review_id: ReviewId, step: str) -> CallSettings:
    """The model and privacy mode of one AI call; the runner and the step share it."""

    settings = deps.get_settings()
    row = deps.store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    return CallSettings(model=model_for(settings, step), privacy_mode=row.privacy_mode)


def _same_call_hashes(request: AiRequest) -> frozenset[str]:
    """The hashes this request has in each privacy mode.

    A finished call is not sent again when the private mode changes (Spec 8.2). A saved
    record keeps the mode it was sent in, so a saved call with either hash is this call.
    """

    return frozenset(
        request_sha256(dataclasses.replace(request, privacy_mode=mode)) for mode in PrivacyMode
    )


class _StepAiCaller:
    """The AI call of one step (S6-M4-T12)."""

    def __init__(
        self,
        *,
        review_id: ReviewId,
        step: str,
        prompt_steps: tuple[str, ...],
        deps: RunDeps,
        cancel: CancelCheck,
        saved_as: str | None = None,
        reuse: bool = True,
    ) -> None:
        self._review_id = review_id
        self._step = step
        # The name the record is saved under; a re-check's calls keep the run's names apart.
        self._saved_as = saved_as or step
        self._prompt_steps = prompt_steps
        self._deps = deps
        self._cancel = cancel
        # False asks the AI again even when a finished call of the same request is saved.
        self._reuse = reuse

    def call(self, build: Callable[[CallSettings], AiRequest], *, attempt: int) -> AiReply:
        refuse_practice(self._review_id)
        deps = self._deps
        call_settings = _call_settings(deps, self._review_id, self._step)
        request = build(call_settings)
        matches = (
            request.step in self._prompt_steps
            and request.model == call_settings.model
            and request.privacy_mode == call_settings.privacy_mode
        )
        if not matches:
            raise ValueError("the request does not match its step and settings")
        reply = self._call_once(request, attempt=attempt)
        if not reply_is_cut_off(reply):
            return reply
        larger = dataclasses.replace(request, max_tokens=max(request.max_tokens, RETRY_MAX_TOKENS))
        return self._call_once(larger, attempt=attempt)

    def _call_once(self, request: AiRequest, *, attempt: int) -> AiReply:
        deps = self._deps
        sha = request_sha256(request)
        same_hashes = _same_call_hashes(request)
        for record in deps.store.load_records(self._review_id) if self._reuse else ():
            if record.request_sha256 not in same_hashes:
                continue
            if record.reply is None:
                continue
            if record.error_code is not None:
                continue
            return record.reply
        if self._cancel():
            raise ReviewCancelled({"review_id": self._review_id, "step": self._step})
        started = deps.clock.now()
        client = deps.ai_client
        if client is None:
            raise ValueError("an AI step needs an AI client")
        try:
            reply = client.complete(request)
        except ModelServiceError as error:
            deps.store.save_record(
                AiRecord(
                    record_id=deps.new_record_id(),
                    schema_version=1,
                    review_id=self._review_id,
                    step=self._saved_as,
                    attempt=attempt,
                    request_sha256=sha,
                    request=request,
                    reply=None,
                    error_code=error.code,
                    started_at=started,
                    finished_at=deps.clock.now(),
                )
            )
            raise
        deps.store.save_record(
            AiRecord(
                record_id=deps.new_record_id(),
                schema_version=1,
                review_id=self._review_id,
                step=self._saved_as,
                attempt=attempt,
                request_sha256=sha,
                request=request,
                reply=reply,
                error_code=None,
                started_at=started,
                finished_at=deps.clock.now(),
            )
        )
        deps.events(
            CallFinished(
                review_id=self._review_id,
                step=self._step,
                attempt=attempt,
                cost_usd=reply.usage.cost_usd,
                input_tokens=reply.usage.input_tokens,
                cached_input_tokens=reply.usage.cached_input_tokens,
                output_tokens=reply.usage.output_tokens,
            )
        )
        return reply


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RunResult:
    """What a sent run did: its status, its error, its place and its cost."""

    status: ReviewStatus
    error: BaseException | None
    step: str | None
    index: int | None
    cost: CostTotal | None


def _save_as_latest(deps: RunDeps, spec: StepSpec, key: str, found: DerivedRecord) -> None:
    """Save a stored output again, so that it is the latest one of its step.

    The pages read the latest output of a step. When an input goes back to an older value, the
    stored output of that value is right, and a later one is not (D2: a copy of derived data).
    """

    record_id = deps.new_record_id()
    deps.store.save_derived(
        dataclasses.replace(
            found,
            record_id=record_id,
            step=spec.name,
            cache_key=f"{key}:{record_id}",
            finished_at=deps.clock.now(),
        )
    )


def run_steps(
    review_id: ReviewId,
    steps: Sequence[StepSpec],
    deps: RunDeps,
    cancel: CancelCheck,
) -> Mapping[str, object]:
    """Run the steps in order, save each one, and return its outputs by step name.

    A step whose cache key is stored is not run again. Its output is saved again when it is not
    the latest one of the step, or when an earlier step ran. It changes no status (N8).
    """

    row = deps.store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    check_steps(steps, deps)

    outputs: dict[str, object] = {}
    output_bytes: dict[str, bytes] = {}
    total = len(steps)
    has_run_a_step = False
    for index, spec in enumerate(steps, start=1):
        if cancel():
            raise ReviewCancelled({"review_id": review_id, "step": spec.name, "index": index})
        deps.events(StepStarted(review_id=review_id, step=spec.name, index=index, total=total))

        raw: dict[RawKind, tuple[bytes, ...]] = {
            kind: tuple(record.payload for record in deps.store.load_raw(review_id, kind))
            for kind in (
                *spec.raw_inputs,
                *spec.optional_raw_inputs,
                *spec.context_raw_inputs,
            )
        }
        inputs = input_hashes(spec, raw, output_bytes)
        call_settings: CallSettings | None
        if spec.prompt_hash is None:
            call_settings = None
        else:
            call_settings = _call_settings(deps, review_id, spec.name)
        key = cache_key(
            spec,
            model=call_settings.model if call_settings is not None else None,
            privacy_mode=call_settings.privacy_mode if call_settings is not None else None,
            inputs=inputs,
        )

        found = deps.store.load_derived(review_id, key)
        is_missing_ai_output = found is None and spec.prompt_hash is not None
        if is_missing_ai_output:
            found = deps.store.load_derived(review_id, input_key(spec, inputs))

        value: object
        data: bytes
        from_store: bool
        if found is not None:
            shape: Any = (
                tuple[spec.output_shape, ...]  # type: ignore[name-defined]
                if spec.output_many
                else spec.output_shape
            )
            value = decode(found.output, shape, part="derived")
            data = found.output
            from_store = True
            latest = deps.store.load_latest_derived(review_id, spec.name)
            is_latest = latest is not None and latest.output == data
            if has_run_a_step or not is_latest:
                _save_as_latest(deps, spec, key, found)
        else:
            ai = (
                _StepAiCaller(
                    review_id=review_id,
                    step=spec.name,
                    prompt_steps=spec.prompt_steps or (spec.name,),
                    deps=deps,
                    cancel=cancel,
                )
                if spec.prompt_hash is not None
                else None
            )
            value = spec.run(
                StepCall(
                    review_id=review_id,
                    raw=raw,
                    outputs=dict(outputs),
                    ai=ai,
                    cancel=cancel,
                    settings=call_settings,
                )
            )
            _check_shape(spec, value)
            data = encode(value)
            save_keys = [input_key(spec, inputs), key] if spec.prompt_hash is not None else [key]
            for save_key in save_keys:
                deps.store.save_derived(
                    DerivedRecord(
                        record_id=deps.new_record_id(),
                        schema_version=1,
                        review_id=review_id,
                        step=spec.name,
                        step_version=spec.version,
                        cache_key=save_key,
                        output=data,
                        finished_at=deps.clock.now(),
                    )
                )
            from_store = False
            has_run_a_step = True

        outputs[spec.name] = value
        output_bytes[spec.name] = data
        deps.events(
            StepFinished(
                review_id=review_id,
                step=spec.name,
                index=index,
                total=total,
                from_store=from_store,
            )
        )
    return MappingProxyType(outputs)


def check_steps(steps: Sequence[StepSpec], deps: RunDeps) -> None:
    names = [spec.name for spec in steps]
    if len(set(names)) != len(names):
        raise ValueError("two steps have the same name")
    seen: list[str] = []
    for spec in steps:
        for name in spec.step_inputs:
            if name not in seen:
                raise ValueError(f"step {spec.name} needs {name}, which does not run before it")
        seen.append(spec.name)
    needs_ai = any(spec.prompt_hash is not None for spec in steps)
    is_missing_client = needs_ai and deps.ai_client is None
    if is_missing_client:
        raise ValueError("an AI step needs an AI client")


def _check_shape(spec: StepSpec, value: object) -> None:
    if spec.output_many:
        fits = isinstance(value, tuple) and all(type(item) is spec.output_shape for item in value)
    else:
        fits = type(value) is spec.output_shape
    if not fits:
        raise TypeError(f"step {spec.name} returned the wrong shape")


def run_sent_review(
    review_id: ReviewId,
    steps: Sequence[StepSpec],
    deps: RunDeps,
    cancel: CancelCheck,
) -> RunResult:
    """Run a sent review, move its status, and return the result; its error is not raised."""

    row = deps.store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    if row.status is not ReviewStatus.RUNNING:
        raise ValueError("a sent review runs only while it is running")

    remembered: list[StepStarted] = []

    def sink(event: Event) -> None:
        if isinstance(event, StepStarted):
            remembered.append(event)
        deps.events(event)

    forwarding = dataclasses.replace(deps, events=sink)
    error: Exception | None = None
    try:
        run_steps(review_id, steps, forwarding, cancel)
    except Exception as caught:
        error = caught

    context: Mapping[str, str | int] = {}
    if isinstance(error, ReviewCancelled):
        context = error.context
    last = remembered[-1] if remembered else None
    step = str(context["step"]) if "step" in context else (last.step if last else None)
    index = int(context["index"]) if "index" in context else (last.index if last else None)

    if error is None:
        status = ReviewStatus.READY_TO_CHECK
    elif isinstance(error, (ModelServiceError, ReviewCancelled)):
        status = ReviewStatus.INTERRUPTED
    else:
        status = ReviewStatus.FAILED
    try:
        deps.store.set_status(review_id, status, deps.clock.now())
    except Exception as caught:
        error = caught
        status = ReviewStatus.RUNNING

    cost: CostTotal | None = None
    with contextlib.suppress(Exception):
        cost = total_cost(deps.store.load_records(review_id))
    known_usd = cost.known_usd if cost is not None else None
    unpriced_calls = cost.unpriced_calls if cost is not None else None

    if isinstance(error, (ModelServiceError, ReviewCancelled)):
        with contextlib.suppress(Exception):
            deps.events(
                ReviewInterrupted(
                    review_id=review_id,
                    code=error.code,
                    step=step,
                    index=index,
                    known_usd=known_usd,
                    unpriced_calls=unpriced_calls,
                )
            )
    elif error is not None:
        code = error.code if isinstance(error, ClauseTracerError) else "internal"
        with contextlib.suppress(Exception):
            deps.events(
                ReviewFailed(
                    review_id=review_id,
                    code=code,
                    step=step,
                    index=index,
                    known_usd=known_usd,
                    unpriced_calls=unpriced_calls,
                )
            )
    return RunResult(status=status, error=error, step=step, index=index, cost=cost)


def sweep_running(store: ReviewStore, lock: EngineLock) -> tuple[ReviewId, ...]:
    """Move every Running review to Interrupted, while the engine lock is held."""

    if not lock.held:
        raise ValueError("the sweep needs the engine lock")
    return store.interrupt_running()


def step_ai_caller(
    *,
    review_id: ReviewId,
    step: str,
    deps: RunDeps,
    cancel: CancelCheck,
    saved_as: str | None = None,
    prompt_steps: tuple[str, ...] | None = None,
    reuse: bool = True,
) -> AiCaller:
    """An AI caller for one step outside a run; every call is saved as a raw record (D8).

    `saved_as` names the saved records and `prompt_steps` the prompt steps that the
    requests may hold (12d-M3-T3); the model and the mode still come from `step`.
    `reuse` false makes every call ask the AI again, as a user's regenerate does
    (S12D-M4-T5); a re-check, a Resume and a Re-run keep the default.
    """

    return _StepAiCaller(
        review_id=review_id,
        step=step,
        prompt_steps=prompt_steps or (step,),
        deps=deps,
        cancel=cancel,
        saved_as=saved_as,
        reuse=reuse,
    )


def step_call_settings(deps: RunDeps, review_id: ReviewId, step: str) -> CallSettings:
    """The model and privacy mode of one step, as a run gives them."""

    return _call_settings(deps, review_id, step)
