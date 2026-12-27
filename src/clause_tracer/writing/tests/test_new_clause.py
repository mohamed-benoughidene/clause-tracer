"""The new clause: its reply, its slots, its reference check and its prompt (12d-M3-T3)."""

import hashlib
from decimal import Decimal

import pytest

from clause_tracer.core import (
    Direction,
    Level,
    NumberRule,
    Position,
    PositionId,
    PositionType,
    Unit,
)
from clause_tracer.writing import PROMPT_FILES, RewritePoint
from clause_tracer.writing.new_clause import (
    NewClauseReply,
    new_clause_scan_context,
    new_clause_slots,
    reference_problem,
)


def _number_position() -> Position:
    return Position(
        id=PositionId("p1"),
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


def test_reply_holds_one_text_and_refuses_another_key() -> None:
    assert NewClauseReply.model_validate({"text": "Payment is due in 30 days."}).text == (
        "Payment is due in 30 days."
    )
    with pytest.raises(ValueError):
        NewClauseReply.model_validate({"text": "x", "edits": []})


def test_a_clause_number_at_the_start_is_a_reference_problem() -> None:
    assert reference_problem("5.4 Payment is due in 30 days.")
    assert reference_problem("(3) Payment is due in 30 days.")


def test_a_reference_to_another_clause_is_a_reference_problem() -> None:
    assert reference_problem("Payment is due as set out in clause 7.")
    assert reference_problem("This applies under Section 2.")


def test_a_plain_clause_has_no_reference_problem() -> None:
    assert not reference_problem("Payment is due within 30 days of the invoice.")
    assert not reference_problem("The supplier keeps 3 copies of the invoice.")


def test_slots_hold_the_topic_points_terms_and_instruction() -> None:
    slots = new_clause_slots(
        placeholder_rule="PLACEHOLDER RULE",
        topic="Payment terms",
        points=(RewritePoint(topic="Payment terms", preferred="pays in 15 days"),),
        defined_terms=("Developer",),
        instruction="Make it short.",
    )
    assert slots == {
        "placeholder_rule": "PLACEHOLDER RULE",
        "topic": "Payment terms",
        "points": "- Payment terms: pays in 15 days",
        "defined_terms": "Developer",
        "instruction": "Make it short.",
    }


def test_slots_name_the_missing_parts() -> None:
    slots = new_clause_slots(
        placeholder_rule="PLACEHOLDER RULE",
        topic="Payment terms",
        points=(),
        defined_terms=(),
        instruction="Make it short.",
    )
    assert slots["points"] == "None. Follow the instruction only."
    assert slots["defined_terms"] == "None given"


def test_slots_refuse_when_there_is_neither_a_point_nor_an_instruction() -> None:
    with pytest.raises(ValueError):
        new_clause_slots(
            placeholder_rule="PLACEHOLDER RULE",
            topic="Payment terms",
            points=(),
            defined_terms=(),
            instruction=None,
        )


def test_scan_context_allows_only_the_preferred_numbers_and_the_instruction() -> None:
    context = new_clause_scan_context(
        instruction="Use 14 days.",
        positions=(_number_position(),),
        defined_roles=("Developer",),
    )
    assert Decimal(30) in context.allowed_numbers
    assert Decimal(14) in context.allowed_numbers
    assert Decimal(45) in context.acceptable_limits


def test_the_prompt_is_locked_in_the_manifest() -> None:
    path = PROMPT_FILES / "new_clause_v1.txt"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest = (PROMPT_FILES / "manifest.toml").read_text(encoding="utf-8")
    text = path.read_text(encoding="utf-8")
    assert f'new_clause_v1 = "{digest}"' in manifest
    assert "{points}" in text
    assert "{defined_terms}" in text
    assert "{instruction}" in text
    assert "{clause" not in text


def test_a_new_clause_may_have_more_than_one_sentence() -> None:
    from clause_tracer.core import FakePiiDetector, ScanFinding
    from clause_tracer.writing.scan import scan_rewrite

    context = new_clause_scan_context(
        instruction=None, positions=(_number_position(),), defined_roles=()
    )
    findings = scan_rewrite(
        "Payment is due within 30 days. Notice is given in writing.",
        context,
        FakePiiDetector({}),
    )
    assert ScanFinding.ADDED_SENTENCE not in findings
