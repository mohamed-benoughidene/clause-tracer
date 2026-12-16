"""The saved calls of one review and their cache use (S10-M7-T1)."""

import io
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import cast

from clause_tracer.cli.cache_report import cache_lines, main
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.core import (
    AiRecord,
    AiReply,
    AiRequest,
    CallInputs,
    PrivacyMode,
    PromptMessage,
    RecordId,
    ReviewId,
    Usage,
    request_sha256,
)

NOW = datetime(2026, 12, 16, 9, 0, 0, tzinfo=UTC)
REVIEW = ReviewId("review-1")
ONE_MESSAGE = (PromptMessage(role="user", text="Position: Payment terms"),)
MARKED_MESSAGES = (
    PromptMessage(role="system", text="rules"),
    PromptMessage(role="user", text="contract"),
    PromptMessage(role="user", text="task"),
)


def _record(
    number: int,
    *,
    messages: tuple[PromptMessage, ...] = ONE_MESSAGE,
    provider: str = "Google",
    input_tokens: int = 10,
    cached_input_tokens: int = 0,
    with_reply: bool = True,
) -> AiRecord:
    request = AiRequest(
        step="match_position",
        prompt_id="match_position",
        prompt_version=1,
        inputs=CallInputs(call_key="1"),
        messages=messages,
        schema_id="schema",
        json_schema={"type": "object"},
        model="anthropic/claude-haiku-5.5",
        privacy_mode=PrivacyMode.ON,
        max_tokens=100,
    )
    reply = (
        AiReply(
            raw_body=b"{}",
            text="x",
            model_used="anthropic/claude-haiku-5.5",
            provider_used=provider,
            usage=Usage(
                input_tokens=input_tokens,
                cached_input_tokens=cached_input_tokens,
                output_tokens=5,
                cost_usd=Decimal("0.0010"),
            ),
            generation_id="gen-1",
        )
        if with_reply
        else None
    )
    return AiRecord(
        record_id=RecordId(f"rec-{number}"),
        schema_version=1,
        review_id=REVIEW,
        step="match_position",
        attempt=1,
        request_sha256=request_sha256(request),
        request=request,
        reply=reply,
        error_code=None if with_reply else "timeout",
        started_at=NOW,
        finished_at=NOW,
    )


def test_line_shows_provider_and_cached_tokens() -> None:
    lines = cache_lines((_record(1, provider="Google", input_tokens=120, cached_input_tokens=100),))

    assert lines[0] == "match_position Google input=120 cached=100 marked=no"


def test_marked_call_is_flagged() -> None:
    lines = cache_lines((_record(1, messages=MARKED_MESSAGES),))

    assert lines[0] == "match_position Google input=10 cached=0 marked=yes"


def test_failed_record_is_left_out() -> None:
    lines = cache_lines((_record(1, with_reply=False), _record(2)))

    assert lines == (
        "match_position Google input=10 cached=0 marked=no",
        "calls 1, marked 0, cached 0",
    )


def test_last_line_counts_calls_marked_and_cached() -> None:
    lines = cache_lines(
        (
            _record(1, messages=MARKED_MESSAGES, cached_input_tokens=50),
            _record(2),
        )
    )

    assert lines[-1] == "calls 2, marked 1, cached 1"


def test_main_returns_2_for_a_review_with_no_reply(tmp_path: Path) -> None:
    env = make_env(tmp_path)

    code = main(["--review", "review-1"], env=env)

    assert code == 2
    assert cast(io.StringIO, env.stdout).getvalue() == "not ready review-1\n"
