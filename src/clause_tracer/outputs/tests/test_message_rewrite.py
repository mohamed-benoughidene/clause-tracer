"""The message rewrite: prompt file, slots and checks (S11-M4-T4)."""

import hashlib
import re
import string
import tomllib

import pytest
from pydantic import ValidationError

from clause_tracer.core import FakePiiDetector, ScanFinding, Tone
from clause_tracer.core.scan_rules import EVALUATIVE_WORDS, FILLER_PHRASES
from clause_tracer.outputs.message_rewrite import (
    PROMPT_FILES,
    MessageProblem,
    MessageRewriteChecked,
    MessageRewriteRefused,
    MessageRewriteReply,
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


def _released() -> dict[str, str]:
    manifest = tomllib.loads((PROMPT_FILES / "manifest.toml").read_text(encoding="utf-8"))
    released: dict[str, str] = manifest["released"]
    return released


def _prompt() -> str:
    return (PROMPT_FILES / "message_rewrite_v1.txt").read_text(encoding="utf-8")


def _check(
    reply_text: str, *, quotes: tuple[str, ...] = QUOTES
) -> MessageRewriteChecked | MessageRewriteRefused:
    return check_message_rewrite(
        template_text=TEMPLATE,
        reply_text=reply_text,
        quotes=quotes,
        context=message_scan_context(template_text=TEMPLATE),
        detector=FakePiiDetector({}),
    )


def test_manifest_locks_every_released_prompt() -> None:
    released = _released()
    for name, digest in released.items():
        content = (PROMPT_FILES / f"{name}.txt").read_bytes()
        assert hashlib.sha256(content).hexdigest() == digest
    for path in PROMPT_FILES.glob("*_v*.txt"):
        assert path.stem in released


def test_the_prompt_uses_exactly_the_slots() -> None:
    after = _prompt().partition("=== user ===")[2]
    names = {
        field
        for _literal, field, _format, _conversion in string.Formatter().parse(after)
        if field is not None
    }
    slots = message_rewrite_slots(
        placeholder_rule="Keep placeholders.", tone=Tone.FORMAL, message_text="The message."
    )
    assert names == set(slots) | {"retry_note"}


def test_the_prompt_has_no_brace_in_its_system_text() -> None:
    before = _prompt().partition("=== user ===")[0]
    assert "{" not in before
    assert "}" not in before


def test_slots_hold_the_tone_and_the_message() -> None:
    slots = message_rewrite_slots(
        placeholder_rule="Keep placeholders.", tone=Tone.FORMAL, message_text="The message."
    )
    assert slots["tone"] == "formal"
    assert slots["message"] == "The message."


def test_an_empty_message_raises() -> None:
    with pytest.raises(ValueError) as error:
        message_rewrite_slots(
            placeholder_rule="Keep placeholders.", tone=Tone.FORMAL, message_text="  "
        )
    assert str(error.value) == "the message is empty"


def test_the_template_itself_passes() -> None:
    assert _check(TEMPLATE) == MessageRewriteChecked(text=TEMPLATE)


def test_a_reworded_first_block_passes() -> None:
    reply = TEMPLATE.replace("Hi [TO],", "Good morning [TO],", 1)
    assert _check(reply) == MessageRewriteChecked(text=reply)


def test_a_changed_number_is_refused() -> None:
    reply = TEMPLATE.replace("30 days or less", "45 days or less")
    refused = _check(reply)
    assert isinstance(refused, MessageRewriteRefused)
    assert refused.problems == ()
    assert refused.findings == (ScanFinding.NUMBER_NOT_ALLOWED,)


def test_a_dropped_number_is_found() -> None:
    reply = TEMPLATE.replace("30", "31")
    refused = _check(reply)
    assert isinstance(refused, MessageRewriteRefused)
    assert refused.problems == (MessageProblem.NUMBER_DROPPED, MessageProblem.QUOTE_DROPPED)
    assert refused.findings == (ScanFinding.NUMBER_NOT_ALLOWED,)
    assert refused.lost == ("30", "Payment is due within 30 days.")


def test_a_dropped_quote_is_found() -> None:
    reply = TEMPLATE.replace("the courts of Wales", "Wales")
    refused = _check(reply)
    assert isinstance(refused, MessageRewriteRefused)
    assert refused.problems == (MessageProblem.QUOTE_DROPPED,)
    assert refused.lost == ("the courts of Wales",)


def test_a_quote_that_the_template_does_not_hold_is_not_required() -> None:
    quotes = (*QUOTES, "never in the message")
    assert _check(TEMPLATE, quotes=quotes) == MessageRewriteChecked(text=TEMPLATE)


def test_a_name_in_place_of_a_marker_is_refused() -> None:
    refused = _check(TEMPLATE.replace("[TO]", "Bob"))
    assert isinstance(refused, MessageRewriteRefused)
    assert refused.problems == (MessageProblem.MARKERS_CHANGED,)


def test_a_marker_moved_out_of_the_last_block_is_refused() -> None:
    moved = _check(TEMPLATE + "\n\nPS")
    assert isinstance(moved, MessageRewriteRefused)
    assert moved.problems == (MessageProblem.MARKERS_CHANGED,)
    doubled = _check(TEMPLATE.replace("Thanks,\n[FROM]", "Thanks,\n[FROM]\n[FROM]"))
    assert isinstance(doubled, MessageRewriteRefused)
    assert doubled.problems == (MessageProblem.MARKERS_CHANGED,)


def test_a_web_address_is_refused() -> None:
    reply = TEMPLATE.replace("Hi [TO],", "Hi [TO], See https://x.example", 1)
    refused = _check(reply)
    assert isinstance(refused, MessageRewriteRefused)
    assert refused.findings == (ScanFinding.WEB_ADDRESS,)


def test_a_law_word_the_template_holds_passes() -> None:
    checked = _check(TEMPLATE)
    assert isinstance(checked, MessageRewriteChecked)


def test_an_added_sentence_is_refused() -> None:
    reply = TEMPLATE.replace("Hi [TO],", "Hi [TO], Thanks again.", 1)
    refused = _check(reply)
    assert isinstance(refused, MessageRewriteRefused)
    assert refused.findings == (ScanFinding.ADDED_SENTENCE,)


def test_an_empty_reply_is_refused() -> None:
    refused = _check("  ")
    assert refused == MessageRewriteRefused(problems=(MessageProblem.EMPTY,), findings=(), lost=())


def test_the_note_names_the_failed_checks() -> None:
    refused = _check(TEMPLATE.replace("30 days or less", "45 days or less"))
    assert isinstance(refused, MessageRewriteRefused)
    note = message_note(refused)
    assert "Write no number that is not in the message." in note
    assert note.endswith("keep every marker, number and marked wording as it is.")


def test_the_reply_model_refuses_another_key() -> None:
    with pytest.raises(ValidationError):
        MessageRewriteReply.model_validate({"text": "x"})


def _prompt_v3() -> str:
    return (PROMPT_FILES / "message_rewrite_v3.txt").read_text(encoding="utf-8")


def test_every_finding_and_problem_has_a_plain_note() -> None:
    # No internal name shows, and each note has a plain sentence between its opening
    # and its last sentence.
    members = [
        MessageRewriteRefused(problems=(), findings=(finding,), lost=()) for finding in ScanFinding
    ]
    members += [
        MessageRewriteRefused(problems=(problem,), findings=(), lost=())
        for problem in MessageProblem
    ]
    assert members
    for refused in members:
        note = message_note(refused)
        assert note.startswith("Your last reply was refused. ")
        assert "_" not in note
        assert len(note.split(". ")) >= 3


def test_the_example_words_of_v3_are_in_the_checks() -> None:
    examples = set(re.findall(r"\u201c([^\u201d]+)\u201d", _prompt_v3()))
    assert examples
    assert examples <= set(FILLER_PHRASES) | set(EVALUATIVE_WORDS)
