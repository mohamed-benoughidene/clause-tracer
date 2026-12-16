"""The real replies taken from one review (S10-M3-T1)."""

from datetime import UTC, datetime
from decimal import Decimal

from clause_tracer.cli.set_fixtures import _count_line, _first_for_each_step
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
CUT_BODY = b'{"choices": [{"finish_reason": "length", "message": {"content": "half"}}]}'


def _record(number: int, *, raw_body: bytes = b"{}") -> AiRecord:
    request = AiRequest(
        step="match_position",
        prompt_id="match_position",
        prompt_version=1,
        inputs=CallInputs(call_key="1"),
        messages=(PromptMessage(role="user", text="Position: Payment terms"),),
        schema_id="schema",
        json_schema={"type": "object"},
        model="anthropic/claude-haiku-5.5",
        privacy_mode=PrivacyMode.ON,
        max_tokens=100,
    )
    return AiRecord(
        record_id=RecordId(f"rec-{number}"),
        schema_version=1,
        review_id=REVIEW,
        step="match_position",
        attempt=1,
        request_sha256=request_sha256(request),
        request=request,
        reply=AiReply(
            raw_body=raw_body,
            text="x",
            model_used="anthropic/claude-haiku-5.5",
            provider_used="Google",
            usage=Usage(
                input_tokens=10,
                cached_input_tokens=0,
                output_tokens=5,
                cost_usd=Decimal("0.0010"),
            ),
            generation_id="gen-1",
        ),
        error_code=None,
        started_at=NOW,
        finished_at=NOW,
    )


def test_real_case_skips_a_cut_off_record() -> None:
    cut = _record(1, raw_body=CUT_BODY)
    good = _record(2)
    assert _first_for_each_step((cut, good)) == (good,)


def test_count_line_counts_both_tries_of_a_cut_pair() -> None:
    cut = _record(1, raw_body=CUT_BODY)
    good = _record(2)
    assert _count_line((cut, good)).startswith("calls 2, ")
