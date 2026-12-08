"""The extraction reply models and their prompt files (S8-M5-T1)."""

import hashlib
import string
import tomllib

from clause_tracer.checking.prompts import PROMPT_FILES, load_prompt
from clause_tracer.checking.replies import (
    REPLY_MODELS,
    ExtractReply,
    GoverningLawReply,
)
from clause_tracer.checking.schema import build_schema
from clause_tracer.core import Answer

TWO_PROMPTS: tuple[tuple[str, int], ...] = (("extract", 1), ("governing_law", 1))


def _slot_names(template: str) -> set[str]:
    return {
        field.split(".")[0].split("[")[0]
        for _, field, _, _ in string.Formatter().parse(template)
        if field is not None
    }


def test_each_reply_builds_a_schema() -> None:
    assert ExtractReply in REPLY_MODELS
    assert GoverningLawReply in REPLY_MODELS
    for model in (ExtractReply, GoverningLawReply):
        schema = build_schema(model)
        assert schema["type"] == "object"
        assert model.SCHEMA_VERSION == 1


def test_manifest_locks_the_new_prompts() -> None:
    manifest = tomllib.loads((PROMPT_FILES / "manifest.toml").read_text(encoding="utf-8"))
    released = manifest["released"]
    for step, version in TWO_PROMPTS:
        name = f"{step}_v{version}"
        data = (PROMPT_FILES / f"{name}.txt").read_bytes()
        assert released[name] == hashlib.sha256(data).hexdigest()


def test_answer_values_are_the_enum_values() -> None:
    prompt = load_prompt("extract", 1)
    text = prompt.system + "\n" + prompt.user_template
    line = next(line for line in text.splitlines() if line.startswith('"answer"'))
    listed = line.removeprefix('"answer"').lstrip(": ")
    assert tuple(listed.split(", ")) == tuple(answer.value for answer in Answer)


def test_the_extract_prompt_has_no_acceptable_limit_slot() -> None:
    names = _slot_names(load_prompt("extract", 1).user_template)
    for banned in ("limit", "preferred", "acceptable", "walk_away"):
        assert not any(banned in name for name in names), banned
