"""Run the openrouter adapter alone: python -m clause_tracer.adapters.openrouter.

Sends one invented request to a fake service that answers with one saved body.
No network, no real key, no real contract (Constitution S1).
"""

import json

import httpx2

from clause_tracer.adapters.openrouter.client import OpenRouterClient
from clause_tracer.adapters.openrouter.request import build_body
from clause_tracer.core import AiRequest, CallInputs, PrivacyMode, PromptMessage

_SAVED_BODY = {
    "id": "gen-0000000001-Aa1Bb2Cc3Dd4",
    "model": "anthropic/claude-haiku-5.5",
    "provider": "Google",
    "choices": [
        {"finish_reason": "stop", "message": {"role": "assistant", "content": '{"clause_ids":[]}'}}
    ],
    "usage": {
        "prompt_tokens": 100,
        "completion_tokens": 5,
        "cost": 0.0001,
        "prompt_tokens_details": {"cached_tokens": 0},
    },
}


def _invented_request() -> AiRequest:
    return AiRequest(
        step="match_position",
        prompt_id="match_position_v2",
        prompt_version=2,
        inputs=CallInputs(call_key="1"),
        messages=(
            PromptMessage(role="system", text="You fill in a form."),
            PromptMessage(role="user", text="Clauses:\n[c1] 5.4 Payment: Pay in 30 days."),
            PromptMessage(role="user", text="Position: Payment terms"),
        ),
        schema_id="position_pass_reply_v1",
        json_schema={
            "type": "object",
            "properties": {"clause_ids": {"type": "array", "items": {"type": "string"}}},
            "required": ["clause_ids"],
            "additionalProperties": False,
        },
        model="anthropic/claude-haiku-5.5",
        privacy_mode=PrivacyMode.ON,
        max_tokens=2000,
    )


def main() -> int:
    request = _invented_request()
    print("body sent:")
    print(json.dumps(build_body(request), indent=2))

    def answer(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, content=json.dumps(_SAVED_BODY).encode())

    with OpenRouterClient(
        key=lambda: "sk-or-v1-invented", transport=httpx2.MockTransport(answer)
    ) as client:
        reply = client.complete(request)
    print("reply:", reply.text, "| provider:", reply.provider_used, "| usage:", reply.usage)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
