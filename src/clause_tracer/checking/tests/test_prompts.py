"""Tests of the prompt files, the loader and the fixed rules (S8-M2-T4)."""

import hashlib
import tomllib
from decimal import Decimal
from pathlib import Path

import pytest

from clause_tracer.checking.prompt_rules import PLACEHOLDER_RULE, SIX_SIGNS_RULES
from clause_tracer.checking.prompts import load_prompt, render_messages
from clause_tracer.core import Level, TextSlot, scan_ai_text
from clause_tracer.core.fakes import FakePiiDetector
from clause_tracer.core.tests.shapes_for_tests import make_scan_context

PROMPT_FILES = Path(__file__).parent.parent / "prompt_files"
TEST_PROMPTS = Path(__file__).parent / "prompts_for_test"
SAMPLE_LINES = PROMPT_FILES / "sample_lines.toml"


def test_load_splits_system_and_user() -> None:
    prompt = load_prompt("demo", 1, folder=TEST_PROMPTS)
    assert prompt.step == "demo"
    assert prompt.version == 1
    assert prompt.system == "You are a demo system."
    assert prompt.user_template == "Clause: {clause}\nRetry: {retry_note}"
    expected = hashlib.sha256((TEST_PROMPTS / "demo_v1.txt").read_bytes()).hexdigest()
    assert prompt.sha256 == expected


def test_missing_separator_raises(tmp_path: Path) -> None:
    (tmp_path / "broken_v1.txt").write_text("no separator here", encoding="utf-8")
    with pytest.raises(ValueError):
        load_prompt("broken", 1, folder=tmp_path)


def test_unused_slot_raises() -> None:
    prompt = load_prompt("demo", 1, folder=TEST_PROMPTS)
    with pytest.raises(ValueError):
        render_messages(prompt, {"clause": "5.4", "retry_note": "", "extra": "x"})


def test_missing_slot_raises() -> None:
    prompt = load_prompt("demo", 1, folder=TEST_PROMPTS)
    with pytest.raises(KeyError):
        render_messages(prompt, {"clause": "5.4"})


def test_manifest_locks_every_released_prompt() -> None:
    manifest = tomllib.loads((PROMPT_FILES / "manifest.toml").read_text(encoding="utf-8"))
    released = manifest["released"]
    for name, sha256 in released.items():
        data = (PROMPT_FILES / f"{name}.txt").read_bytes()
        assert hashlib.sha256(data).hexdigest() == sha256
    for path in PROMPT_FILES.glob("*_v*.txt"):
        assert path.stem in released


def test_placeholder_rule_is_verbatim() -> None:
    assert PLACEHOLDER_RULE == (
        "Placeholders such as ⟦Person 1⟧ stand for hidden names. Write each placeholder "
        "exactly as it appears in the text, never change, translate or invent one."
    )


def test_every_sample_line_passes_the_scans() -> None:
    context = make_scan_context(
        label=Level.UNSURE,
        allowed_numbers=(Decimal(2),),
        quote=(
            "The Developer's total liability is capped at the fees paid, "
            "except as set out in the Master Agreement."
        ),
    )
    detector = FakePiiDetector({})
    lines = tomllib.loads(SAMPLE_LINES.read_text(encoding="utf-8"))
    for entry in lines.values():
        findings = scan_ai_text(entry["text"], TextSlot(entry["slot"]), context, detector)
        assert findings == (), entry["text"]


def test_rules_name_the_six_signs() -> None:
    assert len(SIX_SIGNS_RULES.splitlines()) == 6


def test_a_task_separator_makes_two_user_messages() -> None:
    prompt = load_prompt("demo_task", 1, folder=TEST_PROMPTS)
    assert prompt.user_template == "Contract: {contract}"
    assert prompt.task_template == "Task: {task}\nRetry: {retry_note}"
    messages = render_messages(prompt, {"contract": "C", "task": "T", "retry_note": ""})
    assert [(message.role, message.text) for message in messages] == [
        ("system", "You are a demo system."),
        ("user", "Contract: C"),
        ("user", "Task: T\nRetry: "),
    ]


def test_a_prompt_without_a_task_separator_keeps_one_user_message() -> None:
    prompt = load_prompt("demo", 1, folder=TEST_PROMPTS)
    assert prompt.task_template is None
    assert [m.role for m in render_messages(prompt, {"clause": "5.4", "retry_note": ""})] == [
        "system",
        "user",
    ]


def test_a_slot_of_the_task_part_must_be_given() -> None:
    prompt = load_prompt("demo_task", 1, folder=TEST_PROMPTS)
    with pytest.raises(KeyError):
        render_messages(prompt, {"contract": "C", "retry_note": ""})
    with pytest.raises(ValueError):
        render_messages(prompt, {"contract": "C", "task": "T", "retry_note": "", "extra": "x"})


def test_the_position_prompt_v2_puts_the_contract_first_and_the_task_last() -> None:
    v1 = load_prompt("match_position", 1)
    v2 = load_prompt("match_position", 2)
    assert v1.system == v2.system
    assert "{clauses}" in v2.user_template
    assert "{placeholder_rule}" in v2.user_template
    assert v2.task_template is not None
    for slot in ("{topic}", "{level_sentences}", "{retry_note}"):
        assert slot in v2.task_template
        assert slot not in v2.user_template
    assert "{clauses}" not in v2.task_template
