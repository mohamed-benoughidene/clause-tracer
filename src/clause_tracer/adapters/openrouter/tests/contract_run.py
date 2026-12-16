"""The contract suite: saved answers played through the real client (S9-M4-T5).

Each case in `contract/cases.json` names a sample request, lists the answers the
service gives in order, and says what the client must return or raise, how many
requests it makes and how long it pauses. The handler refuses a request that
differs from the saved one (`contract/requests/<kind>.json`), so a changed
request body fails here. `run_case` takes the transport as a parameter, so the
paid run of stage 9, milestone 6, can run the same cases on a real one.
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx2

from clause_tracer.adapters.openrouter.client import OpenRouterClient
from clause_tracer.adapters.openrouter.tests.samples import sample_request
from clause_tracer.core import AiReply, ModelServiceError

CONTRACT = Path(__file__).parent / "contract"
FIXED_NOW = datetime(2026, 12, 7, 12, 0, 0, tzinfo=UTC)
CANARY_KEY = "sk-or-v1-canary-0000000000000000"
HEADER_NAMES = frozenset(
    {
        "accept",
        "accept-encoding",
        "authorization",
        "connection",
        "content-length",
        "content-type",
        "host",
        "user-agent",
    }
)


def load_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = json.loads((CONTRACT / "cases.json").read_text(encoding="utf-8"))
    real = CONTRACT / "real_cases.json"
    if real.exists():
        cases.extend(json.loads(real.read_text(encoding="utf-8")))
    return cases


def saved_request(kind: str) -> dict[str, Any]:
    body: dict[str, Any] = json.loads(
        (CONTRACT / "requests" / f"{kind}.json").read_text(encoding="utf-8")
    )
    return body


@dataclass
class Outcome:
    reply: AiReply | None
    error: ModelServiceError | None
    requests: int
    unused: int
    sleeps: list[float]


class Handler:
    """Answers each request from the saved list; refuses anything that does not match."""

    def __init__(self, exchanges: list[dict[str, Any]], expected_body: dict[str, Any]) -> None:
        self._exchanges = list(exchanges)
        self._expected = expected_body
        self.requests = 0

    @property
    def unused(self) -> int:
        return len(self._exchanges) - self.requests

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        assert request.method == "POST"
        assert request.url.path == "/api/v1/chat/completions"
        assert set(request.headers) <= HEADER_NAMES
        assert request.headers["authorization"] == f"Bearer {CANARY_KEY}"
        assert json.loads(request.content) == self._expected, "request differs from the saved one"
        assert self.requests < len(self._exchanges), "request with no saved answer"
        exchange = self._exchanges[self.requests]
        self.requests += 1
        if exchange.get("raises") == "connect_error":
            raise httpx2.ConnectError("no route", request=request)
        if exchange.get("raises") == "read_timeout":
            raise httpx2.ReadTimeout("slow", request=request)
        body = exchange["body"]
        content = body.encode("utf-8") if isinstance(body, str) else json.dumps(body).encode()
        return httpx2.Response(exchange["status"], headers=exchange["headers"], content=content)


def run_case(case: dict[str, Any], transport: httpx2.BaseTransport | None = None) -> Outcome:
    handler = Handler(case["exchanges"], saved_request(case["request"]))
    sleeps: list[float] = []
    client = OpenRouterClient(
        key=lambda: CANARY_KEY,
        transport=transport if transport is not None else httpx2.MockTransport(handler),
        sleep=sleeps.append,
        jitter=lambda: 0.5,
        now=lambda: FIXED_NOW,
    )
    reply: AiReply | None = None
    error: ModelServiceError | None = None
    try:
        reply = client.complete(sample_request(case["request"]))
    except ModelServiceError as caught:
        error = caught
    finally:
        client.close()
    return Outcome(reply, error, handler.requests, handler.unused, sleeps)


def reply_summary(reply: AiReply) -> dict[str, Any]:
    cost: Decimal | None = reply.usage.cost_usd
    return {
        "text": reply.text,
        "model_used": reply.model_used,
        "provider_used": reply.provider_used,
        "generation_id": reply.generation_id,
        "input_tokens": reply.usage.input_tokens,
        "cached_input_tokens": reply.usage.cached_input_tokens,
        "output_tokens": reply.usage.output_tokens,
        "cost_usd": None if cost is None else str(cost),
    }
