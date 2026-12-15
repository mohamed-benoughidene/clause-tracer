"""The body of one OpenRouter call, built from an AiRequest (S9-M4-T4).

A pure function: no network, no key, no clock. Spec 6.2 and 8.2 set what the
body asks for. What it never holds is as important: no `temperature`, no
`plugins`, no `tools`, no `usage` setting. The body sends `reasoning` with
effort `none`, so the model does not reason (owner, 13 Dec 2026). The caller chooses
the cache markers through the prompt, not the adapter: consecutive messages of
one role become one message of several text blocks, and every block except the
last carries a cache marker (the shape of the paid probe).
"""

import json
from collections.abc import Mapping, Sequence
from typing import Final

from clause_tracer.core import AiRequest, PrivacyMode, PromptMessage

CACHE_MARKER: dict[str, str] = {"type": "ephemeral"}
KEPT_MIN_ITEMS: frozenset[int] = frozenset({0, 1})
REASONING_OFF: Final[dict[str, str]] = {"effort": "none"}


def build_body(request: AiRequest) -> dict[str, object]:
    """The JSON body of one call to the chat completions endpoint."""

    schema = strict_schema(request.json_schema)
    return {
        "model": request.model,
        "max_tokens": request.max_tokens,
        "stream": False,
        "provider": provider_settings(request.privacy_mode),
        "reasoning": dict(REASONING_OFF),
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": request.schema_id, "strict": True, "schema": schema},
        },
        "messages": content_messages(request.messages),
    }


def encode_body(body: Mapping[str, object]) -> bytes:
    """The exact bytes sent: compact JSON in UTF-8, keys in the order built."""

    return json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def provider_settings(privacy_mode: PrivacyMode) -> dict[str, object]:
    """Private mode asks for zero-retention endpoints only (Spec 8.2).

    Both modes insist that the endpoint supports every parameter sent, so a
    provider that would ignore the strict schema is never chosen.
    """

    if privacy_mode is PrivacyMode.ON:
        return {"zdr": True, "data_collection": "deny", "require_parameters": True}
    return {"require_parameters": True}


def content_messages(messages: Sequence[PromptMessage]) -> list[dict[str, object]]:
    """Group consecutive messages of one role; mark all blocks but the last."""

    groups: list[tuple[str, list[str]]] = []
    for message in messages:
        if groups and groups[-1][0] == message.role:
            groups[-1][1].append(message.text)
        else:
            groups.append((message.role, [message.text]))
    result: list[dict[str, object]] = []
    for role, texts in groups:
        if len(texts) == 1:
            result.append({"role": role, "content": texts[0]})
            continue
        blocks: list[dict[str, object]] = []
        for index, text in enumerate(texts):
            block: dict[str, object] = {"type": "text", "text": text}
            if index < len(texts) - 1:
                block["cache_control"] = dict(CACHE_MARKER)
            blocks.append(block)
        result.append({"role": role, "content": blocks})
    return result


def strict_schema(schema: Mapping[str, object]) -> dict[str, object]:
    """A plain copy of the schema without the item limits a strict provider refuses.

    `maxItems` goes, and `minItems` stays only as 0 or 1. The reply parser of
    the step still checks the real limits.
    """

    cleaned = _clean(schema)
    assert isinstance(cleaned, dict)
    return cleaned


def _clean(node: object) -> object:
    if isinstance(node, Mapping):
        result: dict[str, object] = {}
        for key, value in node.items():
            if key == "maxItems":
                continue
            if key == "minItems" and value not in KEPT_MIN_ITEMS:
                continue
            result[str(key)] = _clean(value)
        return result
    if isinstance(node, (list, tuple)):
        return [_clean(item) for item in node]
    return node
