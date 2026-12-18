"""The AI call of the message rewrite, with its retry (S11-M4-T6)."""

import json

from clause_tracer.checking.prompt_rules import PLACEHOLDER_RULE
from clause_tracer.checking.requests import CallSettings as CheckingCallSettings
from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli.message_call import BROKEN_NOTE, request_message_rewrite
from clause_tracer.core import FakePiiDetector, PiiDetector, PrivacyMode, Tone
from clause_tracer.outputs import (
    MessageProblem,
    MessageRewriteChecked,
    MessageRewriteRefused,
    check_message_rewrite,
    message_note,
    message_rewrite_slots,
    message_scan_context,
)

TEMPLATE = (
    "Hi [TO],\n\n"
    "Thanks for sending the contract. Before I sign, could we look at a few points?\n\n"
    "Payment terms (clause 2.1): could this be 30 days or less?\n"
    "Governing law: could this be changed to ‘the courts of Wales’?\n"
    "Payment terms (clause 2.1): could the clause read ‘Payment is due within 30 days.’?\n\n"
    "Thanks,\n[FROM]"
)
QUOTES = ("the courts of Wales", "Payment is due within 30 days.")
STEP = "message_rewrite"
UNREADABLE = "nope"


def _reply(text: str) -> str:
    return json.dumps({"message": text})


def _good() -> str:
    return _reply(TEMPLATE)


def _changed_number() -> str:
    return _reply(TEMPLATE.replace("30 days or less", "45 days or less"))


def _changed_number_again() -> str:
    return _reply(TEMPLATE.replace("30 days or less", "50 days or less"))


def _slots() -> dict[str, str]:
    return message_rewrite_slots(
        placeholder_rule=PLACEHOLDER_RULE, tone=Tone.FORMAL, message_text=TEMPLATE
    )


def _rewrite(
    replies: list[str], *, detector: PiiDetector | None = None
) -> tuple[MessageRewriteChecked | MessageRewriteRefused, ScriptedAi]:
    ai = ScriptedAi({STEP: replies})
    result = request_message_rewrite(
        ai=ai,
        settings=CheckingCallSettings(model="m", privacy_mode=PrivacyMode.ON),
        call_key=STEP,
        slots=_slots(),
        template_text=TEMPLATE,
        quotes=QUOTES,
        context=message_scan_context(template_text=TEMPLATE),
        detector=detector or FakePiiDetector({}),
    )
    return result, ai


def test_a_good_reply_is_checked() -> None:
    result, ai = _rewrite([_good()])
    assert result == MessageRewriteChecked(text=TEMPLATE)
    assert len(ai.requests) == 1


def test_unreadable_then_good() -> None:
    result, ai = _rewrite([UNREADABLE, _good()])
    assert isinstance(result, MessageRewriteChecked)
    assert len(ai.requests) == 2
    assert BROKEN_NOTE in ai.requests[1].messages[-1].text


def test_a_failed_check_then_good() -> None:
    result, ai = _rewrite([_changed_number(), _good()])
    assert isinstance(result, MessageRewriteChecked)
    assert len(ai.requests) == 2
    refused = check_message_rewrite(
        template_text=TEMPLATE,
        reply_text=TEMPLATE.replace("30 days or less", "45 days or less"),
        quotes=QUOTES,
        context=message_scan_context(template_text=TEMPLATE),
        detector=FakePiiDetector({}),
    )
    assert isinstance(refused, MessageRewriteRefused)
    assert message_note(refused) in ai.requests[1].messages[-1].text


def test_two_unreadable_replies_give_unreadable() -> None:
    result, ai = _rewrite([UNREADABLE, UNREADABLE])
    assert isinstance(result, MessageRewriteRefused)
    assert result.problems == (MessageProblem.UNREADABLE,)
    assert len(ai.requests) == 2


def test_two_failed_checks_give_the_last_refusal() -> None:
    result, ai = _rewrite([_changed_number(), _changed_number_again()])
    expected = check_message_rewrite(
        template_text=TEMPLATE,
        reply_text=TEMPLATE.replace("30 days or less", "50 days or less"),
        quotes=QUOTES,
        context=message_scan_context(template_text=TEMPLATE),
        detector=FakePiiDetector({}),
    )
    assert result == expected
    assert len(ai.requests) == 2
