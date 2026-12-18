"""The AI call of one clause rewrite, with its retry (S11-M3-T2)."""

from decimal import Decimal

import pytest

from clause_tracer.checking.prompt_rules import PLACEHOLDER_RULE
from clause_tracer.checking.prompts import load_prompt
from clause_tracer.checking.requests import CallSettings as CheckingCallSettings
from clause_tracer.checking.requests import build_request
from clause_tracer.checking.schema import build_schema
from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli.rewrite_call import (
    BROKEN_NOTE,
    RewriteUnsure,
    RewriteWritten,
    request_rewrite,
)
from clause_tracer.cli.runner import step_ai_caller, step_call_settings
from clause_tracer.cli.steps import CallSettings
from clause_tracer.cli.tests.steps_for_tests import (
    make_deps,
    make_row,
    never_cancelled,
)
from clause_tracer.core import (
    AiRequest,
    CallInputs,
    Direction,
    FakePiiDetector,
    InMemoryReviewStore,
    Level,
    ModelReplyInvalidError,
    NumberRule,
    Position,
    PositionId,
    PositionType,
    PrivacyMode,
    PromptMessage,
    ReviewId,
    Settings,
    SuggestionFlag,
    Unit,
)
from clause_tracer.writing import (
    PROMPT_FILES,
    RewritePoint,
    RewriteReply,
    rewrite_scan_context,
    rewrite_slots,
)

CLAUSE = "Invoices will be paid within 60 days of the invoice date."
POSITION = Position(
    id=PositionId("payment-terms"),
    topic="Payment terms",
    type=PositionType.NUMBER,
    rule=NumberRule(
        unit=Unit.DAYS,
        direction=Direction.LOWER_IS_BETTER,
        preferred_limit=Decimal(30),
        acceptable_limit=Decimal(45),
    ),
    missing_level=Level.UNSURE,
    why_note=None,
)
GOOD = '{"edits":[{"old":"60 days","new":"30 days"}]}'
REVIEW = ReviewId("r1")


def _slots() -> dict[str, str]:
    return rewrite_slots(
        placeholder_rule=PLACEHOLDER_RULE,
        points=(RewritePoint(topic="Payment terms", preferred="30 days"),),
        instruction=None,
        clause_number="5.4",
        clause_text=CLAUSE,
    )


def _rewrite(
    script: list[str | type[ModelReplyInvalidError]],
) -> tuple[RewriteWritten | RewriteUnsure, ScriptedAi]:
    ai = ScriptedAi({"rewrite": script})
    result = request_rewrite(
        ai=ai,
        settings=CheckingCallSettings(model="m", privacy_mode=PrivacyMode.ON),
        call_key="k",
        slots=_slots(),
        clause_text=CLAUSE,
        context=rewrite_scan_context(
            clause_text=CLAUSE,
            instruction=None,
            positions=(POSITION,),
            defined_roles=(),
            clause_numbers=("5.4",),
        ),
        detector=FakePiiDetector({}),
    )
    return result, ai


def test_the_first_good_reply_is_used() -> None:
    result, ai = _rewrite([GOOD])
    assert result == RewriteWritten(
        text="Invoices will be paid within 30 days of the invoice date."
    )
    assert len(ai.requests) == 1


def test_the_reply_schema_is_allowed() -> None:
    assert build_schema(RewriteReply)
    request = build_request(
        prompt=load_prompt("rewrite", 1, folder=PROMPT_FILES),
        slots=_slots(),
        inputs=CallInputs(call_key="k"),
        model=RewriteReply,
        settings=CheckingCallSettings(model="m", privacy_mode=PrivacyMode.ON),
        max_tokens=2000,
    )
    assert request.step == "rewrite"


def test_a_broken_reply_is_asked_again() -> None:
    result, ai = _rewrite(["nope", GOOD])
    assert isinstance(result, RewriteWritten)
    assert len(ai.requests) == 2
    assert BROKEN_NOTE in ai.requests[1].messages[-1].text


def test_two_broken_replies_are_unsure() -> None:
    result, ai = _rewrite(["nope", "nope"])
    assert result == RewriteUnsure(flag=SuggestionFlag.EDIT_NOT_APPLIED, text=CLAUSE)
    assert len(ai.requests) == 2


def test_a_refused_edit_is_asked_again() -> None:
    refused = '{"edits":[{"old":"90 days","new":"30 days"}]}'
    result, ai = _rewrite([refused, GOOD])
    assert isinstance(result, RewriteWritten)
    assert "edit 1: not_found" in ai.requests[1].messages[-1].text


def test_two_failed_scans_keep_the_last_text() -> None:
    scan = '{"edits":[{"old":"60 days","new":"45 days"}]}'
    result, ai = _rewrite([scan, scan])
    assert result == RewriteUnsure(
        flag=SuggestionFlag.SCAN_FAILED,
        text="Invoices will be paid within 45 days of the invoice date.",
    )
    assert "acceptable_limit" in ai.requests[1].messages[-1].text
    assert "45 days" not in ai.requests[1].messages[-1].text


def test_a_model_reply_error_counts_as_a_broken_reply() -> None:
    result, ai = _rewrite([ModelReplyInvalidError, GOOD])
    assert isinstance(result, RewriteWritten)
    assert len(ai.requests) == 2


def test_the_call_key_is_the_same_on_both_calls() -> None:
    _result, ai = _rewrite(["nope", GOOD])
    keys = [
        request.inputs.call_key for request in ai.requests if isinstance(request.inputs, CallInputs)
    ]
    assert keys == ["k", "k"]


def _settings(*, step_models: tuple[tuple[str, str], ...] = ()) -> Settings:
    return Settings(
        default_model="m1",
        step_models=step_models,
        private_mode_default=True,
        send_why_notes=False,
        auto_delete_days=30,
        data_dir="unused",
        log_level="info",
    )


def _request(*, step: str, model: str, privacy_mode: PrivacyMode) -> AiRequest:
    return AiRequest(
        step=step,
        prompt_id=step,
        prompt_version=1,
        inputs=CallInputs(call_key="k"),
        messages=(PromptMessage(role="user", text="Hi."),),
        schema_id="s",
        json_schema={"type": "object"},
        model=model,
        privacy_mode=privacy_mode,
        max_tokens=10,
    )


def test_step_ai_caller_saves_the_record() -> None:
    store = InMemoryReviewStore()
    store.create_review(make_row("r1"))
    ai = ScriptedAi({"rewrite": ["first"]})
    deps = make_deps(store, ai_client=ai)
    caller = step_ai_caller(review_id=REVIEW, step="rewrite", deps=deps, cancel=never_cancelled)

    def build(settings: CallSettings) -> AiRequest:
        return _request(step="rewrite", model=settings.model, privacy_mode=settings.privacy_mode)

    first = caller.call(build, attempt=1)
    assert first.text == "first"
    assert len(store.load_records(REVIEW)) == 1
    second = caller.call(build, attempt=1)
    assert second.text == "first"
    assert len(ai.requests) == 1


def test_step_ai_caller_refuses_another_step() -> None:
    store = InMemoryReviewStore()
    store.create_review(make_row("r1"))
    deps = make_deps(store, ai_client=ScriptedAi({"extract": ["x"]}))
    caller = step_ai_caller(review_id=REVIEW, step="rewrite", deps=deps, cancel=never_cancelled)

    def build(settings: CallSettings) -> AiRequest:
        return _request(step="extract", model=settings.model, privacy_mode=settings.privacy_mode)

    with pytest.raises(ValueError, match="the request does not match its step and settings"):
        caller.call(build, attempt=1)


def test_step_call_settings_uses_the_step_model() -> None:
    store = InMemoryReviewStore()
    store.create_review(make_row("r1"))
    with_step = make_deps(store, settings=_settings(step_models=(("rewrite", "m2"),)))
    without = make_deps(store, settings=_settings())
    assert step_call_settings(with_step, REVIEW, "rewrite").model == "m2"
    assert step_call_settings(without, REVIEW, "rewrite").model == "m1"
