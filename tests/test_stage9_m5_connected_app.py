"""Stage 9, milestone 5: the Spec 14.5 sample through the real client, with no network (S9-M5-T7).

Run 1 replays the saved stage 8 replies and records every request. Run 2 sends the same
review through `OpenRouterClient` on a fake transport that answers each HTTP body with the
reply that run 1 saw for it. The two runs must save the same replies and the same results.
No real key and no network are used.
"""

import dataclasses
import io
import json
from decimal import Decimal
from pathlib import Path
from typing import cast

import httpx2

import clause_tracer.ingest
from clause_tracer.adapters.openrouter import OpenRouterClient
from clause_tracer.adapters.openrouter.request import build_body, encode_body
from clause_tracer.cli.commands import privacy, review, send, set_key
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.pipeline import ai_input_classes
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.core import (
    AiReply,
    AiRequest,
    PrivacyMode,
    ReplayAiClient,
    ReviewId,
    ReviewStatus,
    Usage,
)

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
REPLAY = ROOT / "tests" / "fixtures" / "stage8" / "replay.json"
CANARY_KEY = "sk-or-v1-canary-2222222222222222"
COST_PER_CALL = Decimal("0.001")


def _reply(text: str) -> AiReply:
    return AiReply(
        raw_body=text.encode(),
        text=text,
        model_used="m1",
        provider_used="recorded",
        usage=Usage(input_tokens=0, cached_input_tokens=0, output_tokens=0, cost_usd=Decimal(0)),
        generation_id="recorded",
    )


class RecordingClient:
    """Replays the saved replies and keeps each request with the reply it got."""

    def __init__(self) -> None:
        recordings: dict[str, str] = json.loads(REPLAY.read_text(encoding="utf-8"))
        self._inner = ReplayAiClient({key: _reply(text) for key, text in recordings.items()})
        self.pairs: list[tuple[AiRequest, AiReply]] = []

    def complete(self, request: AiRequest) -> AiReply:
        reply = self._inner.complete(request)
        self.pairs.append((request, reply))
        return reply


def _envelope(text: str) -> bytes:
    body = {
        "id": "gen-0000000001-Aa1Bb2Cc3Dd4",
        "model": "m1",
        "provider": "recorded",
        "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": text}}],
        "usage": {
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "cost": float(COST_PER_CALL),
            "prompt_tokens_details": {"cached_tokens": 0},
        },
    }
    return json.dumps(body).encode()


def _stdout(env: CliEnv) -> str:
    return cast(io.StringIO, env.stdout).getvalue()


def _run(env: CliEnv) -> ReviewId:
    assert review(env, input_path=SAMPLE_CONTRACT, playbook_path=None) is ExitCode.OK
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    type_one_party(env, review_id)
    assert privacy(env, review_id=review_id, confirm=True) is ExitCode.OK
    assert send(env, review_id=review_id) is ExitCode.OK
    return review_id


def _saved(env: CliEnv, review_id: ReviewId) -> tuple[tuple[str, ...], dict[str, bytes]]:
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None and row.status is ReviewStatus.READY_TO_CHECK
        texts = tuple(
            sorted(
                record.reply.text for record in engine.store.load_records(review_id) if record.reply
            )
        )
        outputs: dict[str, bytes] = {}
        for step in ("match", "extract", "judge", "text", "types"):
            derived = engine.store.load_latest_derived(review_id, step)
            assert derived is not None
            outputs[step] = bytes(derived.output)
    return texts, outputs


def test_sample_review_through_the_real_client_matches_the_replay(tmp_path: Path) -> None:
    replaying = RecordingClient()
    first_env = make_env(tmp_path / "first", ai_client=replaying)
    first_id = _run(first_env)
    first_texts, first_outputs = _saved(first_env, first_id)
    assert replaying.pairs

    answers = {
        encode_body(build_body(request)): _envelope(reply.text)
        for request, reply in replaying.pairs
    }
    used: set[bytes] = set()
    seen_headers: list[httpx2.Headers] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.method == "POST"
        assert str(request.url) == "https://openrouter.ai/api/v1/chat/completions"
        seen_headers.append(request.headers)
        body = bytes(request.content)
        assert body in answers, "the app sent a body that the replay never saw"
        used.add(body)
        return httpx2.Response(200, content=answers[body])

    transport = httpx2.MockTransport(handler)

    def make_client(key: object) -> OpenRouterClient:
        assert callable(key)
        return OpenRouterClient(key=key, transport=transport, sleep=lambda seconds: None)

    base = make_env(tmp_path / "second")
    second_env = dataclasses.replace(
        base,
        ask_key=lambda prompt: CANARY_KEY,
        make_ai_client=make_client,
        input_classes=ai_input_classes(),
    )
    assert set_key(second_env) is ExitCode.OK
    second_id = _run(second_env)
    second_texts, second_outputs = _saved(second_env, second_id)

    assert second_texts == first_texts
    assert second_outputs == first_outputs
    assert used == set(answers), "a saved reply was never asked for"
    assert seen_headers
    for headers in seen_headers:
        assert headers["Authorization"] == f"Bearer {CANARY_KEY}"
    with open_engine(second_env) as engine:
        row = engine.store.load_review(second_id)
        assert row is not None and row.privacy_mode is PrivacyMode.ON
    assert "$" not in _stdout(second_env)
    assert CANARY_KEY not in _stdout(second_env)
