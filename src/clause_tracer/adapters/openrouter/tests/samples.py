"""Two sample requests for the adapter tests (S9-M4-T6). Only `core` shapes."""

from clause_tracer.core import AiRequest, CallInputs, PrivacyMode, PromptMessage

SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "clause_ids": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 9},
        "note": {"type": "array", "items": {"type": "string"}, "minItems": 1},
    },
    "required": ["clause_ids", "note"],
    "additionalProperties": False,
}


def sample_request(kind: str) -> AiRequest:
    """`cached_private`: three messages, private mode on. `plain_open`: two, private mode off."""

    messages: tuple[PromptMessage, ...]
    if kind == "cached_private":
        messages = (
            PromptMessage(role="system", text="You fill in a form."),
            PromptMessage(role="user", text="Clauses:\n[c1] 5.4 Payment: Pay in 30 days."),
            PromptMessage(role="user", text="Position: Payment terms"),
        )
        mode = PrivacyMode.ON
    elif kind == "plain_open":
        messages = (
            PromptMessage(role="system", text="You fill in a form."),
            PromptMessage(role="user", text="Position: Payment terms"),
        )
        mode = PrivacyMode.OFF
    else:
        raise ValueError(f"no sample request named {kind}")
    return AiRequest(
        step="match_position",
        prompt_id="match_position_v2",
        prompt_version=2,
        inputs=CallInputs(call_key="1"),
        messages=messages,
        schema_id="position_pass_reply_v1",
        json_schema=SCHEMA,
        model="anthropic/claude-haiku-5.5",
        privacy_mode=mode,
        max_tokens=2000,
    )
