"""Reading the answer of OpenRouter (S9-M4-T5).

`read_answer` turns one HTTP answer into an `AiReply` or a `Failure`. The exact
bytes go into `AiReply.raw_body` before anything else is read (D8). Money is
read as `Decimal`, never as a float. A reply that stopped early (`length`,
`content_filter`, `error`) is returned as it is: its text is cut or empty, and
the exact bytes are saved by the runner. A reply cut at the token limit is
asked again once with a larger limit by the runner (S10-M6); a cut reply with
no content has the empty text. An answer that cannot be used still keeps the
cost its body names, because the service charges for it (S9-M6-T2).
"""

import dataclasses
import json
from collections.abc import Mapping
from decimal import Decimal

from clause_tracer.adapters.openrouter.failures import Failure, failure_for_status
from clause_tracer.core import AiReply, ModelReplyInvalidError, Usage

UNKNOWN_PROVIDER = "unknown"


def read_answer(
    status: int,
    raw: bytes,
    *,
    retry_after_seconds: int | None,
    private: bool,
    step: str,
) -> AiReply | Failure:
    """One reply, or the failure that the status and the body mean."""

    data = _read_json(raw)
    answer = _answer(
        data,
        status,
        raw,
        retry_after_seconds=retry_after_seconds,
        private=private,
        step=step,
    )
    if isinstance(answer, AiReply):
        return answer
    return dataclasses.replace(answer, cost_usd=_reported_cost(data))


def _answer(
    data: object,
    status: int,
    raw: bytes,
    *,
    retry_after_seconds: int | None,
    private: bool,
    step: str,
) -> AiReply | Failure:
    error = _error_object(data)
    if status != 200:
        return failure_for_status(
            status, error, retry_after_seconds=retry_after_seconds, private=private, step=step
        )
    if error is not None and not _has_choices(data):
        code = error.get("code")
        inner_status = code if isinstance(code, int) and not isinstance(code, bool) else 0
        return failure_for_status(
            inner_status,
            error,
            retry_after_seconds=retry_after_seconds,
            private=private,
            step=step,
        )
    return _reply_from(data, raw, step=step)


def _reply_from(data: object, raw: bytes, *, step: str) -> AiReply | Failure:
    invalid = Failure(ModelReplyInvalidError({"step": step, "status": 200}), retry=False)
    if not isinstance(data, Mapping):
        return invalid
    choices = data.get("choices")
    first = choices[0] if isinstance(choices, list) and choices else None
    message = first.get("message") if isinstance(first, Mapping) else None
    content = message.get("content") if isinstance(message, Mapping) else None
    finish_reason = first.get("finish_reason") if isinstance(first, Mapping) else None
    is_cut_reply_with_no_content = content is None and finish_reason == "length"
    if is_cut_reply_with_no_content:
        content = ""
    model = data.get("model")
    generation_id = data.get("id")
    usage = _usage(data.get("usage"))
    if not (
        isinstance(content, str)
        and isinstance(model, str)
        and isinstance(generation_id, str)
        and usage is not None
    ):
        return invalid
    provider = data.get("provider")
    return AiReply(
        raw_body=raw,
        text=content,
        model_used=model,
        provider_used=provider if isinstance(provider, str) and provider else UNKNOWN_PROVIDER,
        usage=usage,
        generation_id=generation_id,
    )


def _usage(value: object) -> Usage | None:
    if not isinstance(value, Mapping):
        return None
    prompt_tokens = _count(value.get("prompt_tokens"))
    completion_tokens = _count(value.get("completion_tokens"))
    details = value.get("prompt_tokens_details")
    cached_value = details.get("cached_tokens") if isinstance(details, Mapping) else None
    # A missing or null count means that nothing was read from a cache.
    cached = 0 if cached_value is None else _count(cached_value)
    if prompt_tokens is None or completion_tokens is None or cached is None:
        return None
    return Usage(
        input_tokens=prompt_tokens,
        cached_input_tokens=cached,
        output_tokens=completion_tokens,
        cost_usd=_money(value.get("cost")),
    )


def _reported_cost(data: object) -> Decimal | None:
    usage = data.get("usage") if isinstance(data, Mapping) else None
    return _money(usage.get("cost")) if isinstance(usage, Mapping) else None


def _count(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _money(value: object) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        return None
    return Decimal(value) if value >= 0 else None


def _read_json(raw: bytes) -> object:
    try:
        return json.loads(raw, parse_float=Decimal)
    except ValueError:
        return None


def _error_object(data: object) -> Mapping[str, object] | None:
    if isinstance(data, Mapping):
        error = data.get("error")
        if isinstance(error, Mapping):
            return error
    return None


def _has_choices(data: object) -> bool:
    return isinstance(data, Mapping) and bool(data.get("choices"))
