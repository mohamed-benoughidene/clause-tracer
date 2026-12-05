"""The hand-written runner (S6-M4-T11; ADR 0005, system design 7).

The runner works per review, keeps no module-level state, and finds a
finished step by its cache key before it runs anything again.
"""

import dataclasses
from collections.abc import Callable, Mapping, Sequence
from types import MappingProxyType
from typing import Any

from clause_tracer.adapters.storage.codec import decode, encode
from clause_tracer.cli.events import CallFinished, EventSink, StepFinished, StepStarted
from clause_tracer.cli.settings_file import SettingsGetter
from clause_tracer.cli.steps import (
    CallSettings,
    StepCall,
    StepSpec,
    cache_key,
    input_hashes,
    model_for,
)
from clause_tracer.core import (
    AiClient,
    AiRecord,
    AiReply,
    AiRequest,
    CancelCheck,
    Clock,
    DerivedRecord,
    ModelServiceError,
    PrivacyMode,
    RawKind,
    RecordId,
    ReviewCancelled,
    ReviewId,
    ReviewNotFoundError,
    ReviewStore,
    request_sha256,
)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RunDeps:
    """What a run needs from its caller."""

    store: ReviewStore
    clock: Clock
    events: EventSink
    get_settings: SettingsGetter
    ai_client: AiClient | None
    new_record_id: Callable[[], RecordId]


class _StepAiCaller:
    """The AI call of one step (S6-M4-T12)."""

    def __init__(
        self,
        *,
        review_id: ReviewId,
        step: str,
        deps: RunDeps,
        cancel: CancelCheck,
    ) -> None:
        self._review_id = review_id
        self._step = step
        self._deps = deps
        self._cancel = cancel

    def call(self, build: Callable[[CallSettings], AiRequest], *, attempt: int) -> AiReply:
        deps = self._deps
        settings = deps.get_settings()
        row = deps.store.load_review(self._review_id)
        if row is None:
            raise ReviewNotFoundError({"review_id": self._review_id})
        call_settings = CallSettings(
            model=model_for(settings, self._step), privacy_mode=row.privacy_mode
        )
        request = build(call_settings)
        matches = (
            request.step == self._step
            and request.model == call_settings.model
            and request.privacy_mode == call_settings.privacy_mode
        )
        if not matches:
            raise ValueError("the request does not match its step and settings")
        sha = request_sha256(request)
        for record in deps.store.load_records(self._review_id):
            if record.request_sha256 != sha:
                continue
            if record.reply is None or record.error_code is not None:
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
                    step=self._step,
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
                step=self._step,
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


def run_steps(
    review_id: ReviewId,
    steps: Sequence[StepSpec],
    deps: RunDeps,
    cancel: CancelCheck,
) -> Mapping[str, object]:
    """Run the steps in order, save each one, and return its outputs by step name.

    A step whose cache key is stored is not run again. It changes no status (N8).
    """

    row = deps.store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    _check_steps(steps, deps)

    outputs: dict[str, object] = {}
    output_bytes: dict[str, bytes] = {}
    ran_again = False
    total = len(steps)
    for index, spec in enumerate(steps, start=1):
        if cancel():
            raise ReviewCancelled({"review_id": review_id, "step": spec.name, "index": index})
        deps.events(StepStarted(review_id=review_id, step=spec.name, index=index, total=total))

        raw: dict[RawKind, tuple[bytes, ...]] = {
            kind: tuple(record.payload for record in deps.store.load_raw(review_id, kind))
            for kind in spec.raw_inputs
        }
        inputs = input_hashes(spec, raw, output_bytes)
        model: str | None
        privacy_mode: PrivacyMode | None
        if spec.prompt_hash is None:
            model = None
            privacy_mode = None
        else:
            model = model_for(deps.get_settings(), spec.name)
            privacy_mode = row.privacy_mode
        key = cache_key(spec, model=model, privacy_mode=privacy_mode, inputs=inputs)

        found = deps.store.load_derived(review_id, key)
        if found is None and spec.prompt_hash is not None and not ran_again:
            latest = deps.store.load_latest_derived(review_id, spec.name)
            if latest is not None and latest.step_version == spec.version:
                found = latest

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
        else:
            ran_again = True
            ai = (
                _StepAiCaller(review_id=review_id, step=spec.name, deps=deps, cancel=cancel)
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
                )
            )
            _check_shape(spec, value)
            data = encode(value)
            deps.store.save_derived(
                DerivedRecord(
                    record_id=deps.new_record_id(),
                    schema_version=1,
                    review_id=review_id,
                    step=spec.name,
                    step_version=spec.version,
                    cache_key=key,
                    output=data,
                    finished_at=deps.clock.now(),
                )
            )
            from_store = False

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


def _check_steps(steps: Sequence[StepSpec], deps: RunDeps) -> None:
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
    if needs_ai and deps.ai_client is None:
        raise ValueError("an AI step needs an AI client")


def _check_shape(spec: StepSpec, value: object) -> None:
    if spec.output_many:
        fits = isinstance(value, tuple) and all(type(item) is spec.output_shape for item in value)
    else:
        fits = type(value) is spec.output_shape
    if not fits:
        raise TypeError(f"step {spec.name} returned the wrong shape")
