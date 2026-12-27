"""The step shape and the cache key (S6-M4-T10, Q-F1, open question 6).

A step says what it needs, what it returns and how to run it. The cache
key is the SHA-256 of one canonical JSON object of six named fields, and
a field a step does not use is null (ADR 0005, amendment of 3 Dec 2026).
"""

import dataclasses
import hashlib
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Protocol

import clause_tracer.core
from clause_tracer.core import (
    AiReply,
    AiRequest,
    CancelCheck,
    PrivacyMode,
    RawKind,
    ReviewId,
    Settings,
    canonical_json_bytes,
)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class CallSettings:
    """What one AI call needs from the settings and the review's row."""

    model: str
    privacy_mode: PrivacyMode


class AiCaller(Protocol):
    """One AI call of a step: build the request, send it, return the reply."""

    def call(self, build: Callable[[CallSettings], AiRequest], *, attempt: int) -> AiReply: ...


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class StepCall:
    """What one step is given when it runs.

    `settings` is filled for a step that has a prompt hash, with the same
    model and privacy mode that its AI caller uses (S8-M4-T6).
    """

    review_id: ReviewId
    raw: Mapping[RawKind, tuple[bytes, ...]]
    outputs: Mapping[str, object]
    ai: AiCaller | None
    cancel: CancelCheck
    settings: CallSettings | None = None


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class StepSpec:
    """One step of a run: its name, inputs, output and code.

    `prompt_steps` names the prompt steps that this step sends, when they
    differ from its own name; an empty tuple means `(name,)` (S8-M4-T6).
    `data_files` names the owner files that the step reads (word lists, panel
    sentences). The key holds the hash of each file, so an edit of one makes
    the step run again (S9-M3-T7).
    `optional_raw_inputs` are hashed only when they hold a record, so a step
    that gains one keeps its key while the record is absent (12d-M3-T1). When
    one of them holds a record, `context_raw_inputs` and `optional_prompt_hash`
    join the key too; with no record they are kept out, so today's keys do not
    move. The party details are the context: the note gate reads them.
    """

    name: str
    version: int
    output_shape: type
    output_many: bool
    prompt_hash: str | None
    raw_inputs: tuple[RawKind, ...]
    step_inputs: tuple[str, ...]
    run: Callable[[StepCall], object]
    prompt_steps: tuple[str, ...] = ()
    data_files: tuple[Path, ...] = ()
    optional_raw_inputs: tuple[RawKind, ...] = ()
    context_raw_inputs: tuple[RawKind, ...] = ()
    optional_prompt_hash: str | None = None

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z][a-z0-9_]*", self.name):
            raise ValueError("a step name is lower-case letters, digits and _")
        if self.version < 1:
            raise ValueError("a step version is 1 or more")
        is_core_shape = dataclasses.is_dataclass(self.output_shape) and (
            getattr(clause_tracer.core, self.output_shape.__name__, None) is self.output_shape
        )
        if not is_core_shape:
            raise ValueError("a step's output is a shape exported from clause_tracer.core")
        is_prompt_hash = self.prompt_hash is None or re.fullmatch(r"[0-9a-f]{64}", self.prompt_hash)
        if not is_prompt_hash:
            raise ValueError("a prompt hash is 64 lower-case hex digits")
        is_optional_hash = self.optional_prompt_hash is None or re.fullmatch(
            r"[0-9a-f]{64}", self.optional_prompt_hash
        )
        if not is_optional_hash:
            raise ValueError("an optional prompt hash is 64 lower-case hex digits")


def model_for(settings: Settings, step: str) -> str:
    """The model this step uses: its own model, or the default one."""

    return dict(settings.step_models).get(step, settings.default_model)


def input_hashes(
    spec: StepSpec,
    raw: Mapping[RawKind, tuple[bytes, ...]],
    output_bytes: Mapping[str, bytes],
) -> dict[str, str | tuple[str, ...]]:
    """The hashes of every input this step reads, in save order."""

    hashes: dict[str, str | tuple[str, ...]] = {}
    for kind in spec.raw_inputs:
        hashes[f"raw:{kind.value}"] = tuple(
            hashlib.sha256(payload).hexdigest() for payload in raw[kind]
        )
    if any(raw.get(kind) for kind in spec.optional_raw_inputs):
        for kind in (*spec.optional_raw_inputs, *spec.context_raw_inputs):
            hashes[f"raw:{kind.value}"] = tuple(
                hashlib.sha256(payload).hexdigest() for payload in raw.get(kind, ())
            )
        if spec.optional_prompt_hash is not None:
            hashes["prompt:optional"] = spec.optional_prompt_hash
    for name in spec.step_inputs:
        hashes[f"step:{name}"] = hashlib.sha256(output_bytes[name]).hexdigest()
    return hashes


def cache_key(
    spec: StepSpec,
    *,
    model: str | None,
    privacy_mode: PrivacyMode | None,
    inputs: Mapping[str, str | tuple[str, ...]],
) -> str:
    """The key a finished step is found by (Q-F1, open question 6)."""

    parts: dict[str, object] = {
        "step": spec.name,
        "version": spec.version,
        "prompt_hash": spec.prompt_hash,
        "model": model,
        "privacy_mode": privacy_mode,
        "inputs": dict(inputs),
    }
    if spec.data_files:
        parts["data_files"] = [
            hashlib.sha256(path.read_bytes()).hexdigest() for path in spec.data_files
        ]
    return hashlib.sha256(canonical_json_bytes(parts)).hexdigest()


def input_key(spec: StepSpec, inputs: Mapping[str, str | tuple[str, ...]]) -> str:
    """The key of an AI output without its model and privacy mode (N5)."""

    return cache_key(spec, model=None, privacy_mode=None, inputs=inputs)
