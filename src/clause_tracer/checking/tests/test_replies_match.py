"""The match reply models and their prompt files (S8-M4-T3)."""

import hashlib
import string
import tomllib

import pytest

from clause_tracer.checking.prompt_rules import PLACEHOLDER_RULE
from clause_tracer.checking.prompts import PROMPT_FILES, load_prompt
from clause_tracer.checking.replies import (
    REPLY_MODELS,
    ClausePassReply,
    ClauseTypeReply,
    ExtractReply,
    GoverningLawReply,
    JudgeReply,
    PairReply,
    PositionPassReply,
    VagueTextReply,
    WordsTextReply,
    bare_id,
    clause_id_with_part,
)
from clause_tracer.checking.requests import CallSettings, build_request
from clause_tracer.checking.schema import build_schema
from clause_tracer.core import AiRequest, PrivacyMode, StepInputs, request_sha256

FOUR_PROMPTS: tuple[tuple[str, int], ...] = (
    ("match_position", 1),
    ("match_clause", 1),
    ("match_pair", 1),
    ("match_pair", 2),
)


def _slot_names(template: str) -> set[str]:
    return {
        field.split(".")[0].split("[")[0]
        for _, field, _, _ in string.Formatter().parse(template)
        if field is not None
    }


def _pair_request(version: int) -> AiRequest:
    return build_request(
        prompt=load_prompt("match_pair", version),
        slots={
            "placeholder_rule": PLACEHOLDER_RULE,
            "topic": "Payment days",
            "clause": "[c1] 1 Payment: net 30 days",
        },
        inputs=StepInputs(),
        model=PairReply,
        settings=CallSettings(model="test-model", privacy_mode=PrivacyMode.ON),
        max_tokens=200,
    )


def test_each_reply_model_builds_a_schema() -> None:
    assert set(REPLY_MODELS) == {
        PositionPassReply,
        ClausePassReply,
        PairReply,
        ExtractReply,
        GoverningLawReply,
        JudgeReply,
        VagueTextReply,
        WordsTextReply,
        ClauseTypeReply,
    }
    for model in REPLY_MODELS:
        schema = build_schema(model)
        assert schema["type"] == "object"
        assert model.SCHEMA_VERSION == 1  # type: ignore[attr-defined]


def test_manifest_locks_the_four_prompts() -> None:
    manifest = tomllib.loads((PROMPT_FILES / "manifest.toml").read_text(encoding="utf-8"))
    released = manifest["released"]
    for step, version in FOUR_PROMPTS:
        name = f"{step}_v{version}"
        data = (PROMPT_FILES / f"{name}.txt").read_bytes()
        assert released[name] == hashlib.sha256(data).hexdigest()


def test_v1_and_v2_pair_prompts_differ() -> None:
    assert load_prompt("match_pair", 1).sha256 != load_prompt("match_pair", 2).sha256
    assert request_sha256(_pair_request(1)) != request_sha256(_pair_request(2))


def test_each_prompt_has_the_placeholder_rule_and_retry_slots() -> None:
    for step, version in FOUR_PROMPTS:
        prompt = load_prompt(step, version)
        assert "placeholder_rule" in _slot_names(prompt.user_template)
        last_line = prompt.user_template.splitlines()[-1]
        assert "retry_note" in _slot_names(last_line)


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        ("7.1", "7.1"),
        ("[7.1]", "7.1"),
        ("(1)", "(1)"),
        ("[(1)]", "(1)"),
        ("[[7.1]]", "[[7.1]]"),
        ("[7.1", "[7.1"),
        ("7.1]", "7.1]"),
        (" [7.1] ", " [7.1] "),
        ("[ 7.1 ]", "[ 7.1 ]"),
        ("[zz]", "[zz]"),
        ("[]", "[]"),
        ("", ""),
    ],
)
def test_an_id_loses_only_the_brackets_of_the_prompt(item: str, expected: str) -> None:
    assert bare_id(item, frozenset({"7.1", "(1)"})) == expected


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        ("[2] 2", "2"),
        ("[6.2(a)] (a)", "6.2(a)"),
        ("[7.1] more text", "[7.1] more text"),
        ("[99] 2", "[99] 2"),
        ("[2] ", "[2] "),
        ("[2", "[2"),
    ],
)
def test_a_bracketed_id_with_text_after_it_is_read_as_the_id(item: str, expected: str) -> None:
    assert bare_id(item, frozenset({"2", "6.2(a)", "7.1"})) == expected


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        ("9a", "9"),
        ("10a iii", "10a"),
        ("10a.iii", "10a"),
        ("9(a)(iii)", "9"),
        ("9(A)", "9"),
        ("7a", "7a"),
        ("9.1", "9.1"),
        ("9x1", "9x1"),
        ("19a", "19a"),
        ("[99] 2", "[99] 2"),
        ("[7a] 2", "[7a] 2"),
    ],
)
def test_a_clause_id_with_lettered_parts_is_read_as_the_longest_known_id(
    item: str, expected: str
) -> None:
    known = frozenset({"7a", "9", "10", "10a", "19.5"})
    assert clause_id_with_part(item, known) == expected


def test_a_part_is_never_a_digit_so_9_1_stays_unknown() -> None:
    assert clause_id_with_part("9.1", frozenset({"9"})) == "9.1"
    assert clause_id_with_part("19a", frozenset({"9"})) == "19a"


def test_a_position_id_is_never_shortened_by_a_part() -> None:
    assert bare_id("7a", frozenset({"7"})) == "7a"
    assert clause_id_with_part("7a", frozenset({"7"})) == "7"
