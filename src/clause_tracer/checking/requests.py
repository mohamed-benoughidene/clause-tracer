"""The request builder of one checking step (S8-M2-T6).

A request is built from a loaded prompt, the slot values, the step's own
inputs and the reply model. The schema is part of the request, so its hash
covers it. Every retry changes the request on purpose, through the
`retry_note` slot: an identical request would hit the saved record of the
cache instead of asking again.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from pydantic import BaseModel

from clause_tracer.checking.prompts import Prompt, render_messages
from clause_tracer.checking.schema import build_schema, schema_id
from clause_tracer.core import AiRequest, PrivacyMode, StepInputs


@dataclass(frozen=True, slots=True, kw_only=True)
class CallSettings:
    """The two call settings a step needs; `cli` converts its own shape to this."""

    model: str
    privacy_mode: PrivacyMode


def build_request(
    *,
    prompt: Prompt,
    slots: Mapping[str, str],
    inputs: StepInputs,
    model: type[BaseModel],
    settings: CallSettings,
    max_tokens: int,
    retry_note: str | None = None,
) -> AiRequest:
    """One complete AI request, with every slot filled and the schema in it."""

    filled = dict(slots)
    filled["retry_note"] = retry_note or ""
    return AiRequest(
        step=prompt.step,
        prompt_id=f"{prompt.step}_v{prompt.version}",
        prompt_version=prompt.version,
        inputs=inputs,
        messages=render_messages(prompt, filled),
        schema_id=schema_id(model),
        json_schema=build_schema(model),
        model=settings.model,
        privacy_mode=settings.privacy_mode,
        max_tokens=max_tokens,
    )
