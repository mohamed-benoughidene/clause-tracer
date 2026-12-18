"""The rewrite prompt file and its slots (S11-M2-T2)."""

import hashlib
import string
import tomllib

import pytest

from clause_tracer.writing.slots import (
    NO_CLAUSE_NUMBER,
    NO_INSTRUCTION,
    NO_POINTS,
    PROMPT_FILES,
    RewritePoint,
    rewrite_slots,
)


def _released() -> dict[str, str]:
    manifest = tomllib.loads((PROMPT_FILES / "manifest.toml").read_text(encoding="utf-8"))
    released: dict[str, str] = manifest["released"]
    return released


def _prompt() -> str:
    return (PROMPT_FILES / "rewrite_v1.txt").read_text(encoding="utf-8")


def _slots(*, points: list[RewritePoint], instruction: str | None = None) -> dict[str, str]:
    return rewrite_slots(
        placeholder_rule="Keep placeholders.",
        points=points,
        instruction=instruction,
        clause_number=None,
        clause_text="The clause.",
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
    assert names == set(_slots(points=[RewritePoint(topic="Notice", preferred="14 days")])) | {
        "retry_note"
    }


def test_the_prompt_has_no_brace_in_its_system_text() -> None:
    before = _prompt().partition("=== user ===")[0]
    assert "{" not in before
    assert "}" not in before


def test_points_are_listed_one_each() -> None:
    slots = _slots(
        points=[
            RewritePoint(topic="Payment terms", preferred="Pay within 30 days"),
            RewritePoint(topic="Notice", preferred="14 days"),
        ]
    )
    assert slots["points"] == "- Payment terms: Pay within 30 days\n- Notice: 14 days"


def test_no_instruction_gives_none_given() -> None:
    point = [RewritePoint(topic="Notice", preferred="14 days")]
    assert _slots(points=point, instruction=None)["instruction"] == NO_INSTRUCTION
    assert _slots(points=point, instruction="")["instruction"] == NO_INSTRUCTION
    assert _slots(points=point, instruction="  ")["instruction"] == NO_INSTRUCTION
    assert (
        _slots(points=point, instruction="Make it 30 days. ")["instruction"] == "Make it 30 days."
    )


def test_no_clause_number_gives_a_fixed_text() -> None:
    for number in (None, ""):
        slots = rewrite_slots(
            placeholder_rule="Keep placeholders.",
            points=[],
            instruction="Shorten it.",
            clause_number=number,
            clause_text="The clause.",
        )
        assert slots["clause_number"] == NO_CLAUSE_NUMBER


def test_no_points_with_an_instruction_is_allowed() -> None:
    slots = _slots(points=[], instruction="Shorten it.")
    assert slots["points"] == NO_POINTS


def test_no_points_and_no_instruction_raises() -> None:
    for instruction in (None, "", "  "):
        with pytest.raises(ValueError, match="^a rewrite needs a point or an instruction$"):
            _slots(points=[], instruction=instruction)
