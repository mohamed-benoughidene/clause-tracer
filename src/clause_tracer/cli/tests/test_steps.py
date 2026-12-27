"""The step shape and the cache key (S6-M4-T10, Q-F1)."""

import dataclasses
import hashlib
from collections.abc import Mapping
from pathlib import Path

import pytest

from clause_tracer.checking.ai_text import WORDS_NOTE_PROMPT
from clause_tracer.cli.pipeline import NoDetector, sent_steps
from clause_tracer.cli.steps import (
    StepSpec,
    cache_key,
    input_hashes,
    model_for,
)
from clause_tracer.core import (
    PrivacyMode,
    RawKind,
    Settings,
    Wording,
    WrittenBy,
    canonical_json_bytes,
)
from clause_tracer.ingest import read_file

GOOD_HASH = "0" * 64


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class _Outside:
    text: str


def _spec(**changes: object) -> StepSpec:
    base = StepSpec(
        name="count",
        version=1,
        output_shape=Wording,
        output_many=False,
        prompt_hash=None,
        raw_inputs=(RawKind.PASTED_TEXT,),
        step_inputs=(),
        run=lambda call: Wording(text="1", written_by=WrittenBy.CODE),
    )
    return dataclasses.replace(base, **changes)  # type: ignore[arg-type]


def _key(
    spec: StepSpec,
    *,
    model: str | None = "m1",
    privacy_mode: PrivacyMode | None = PrivacyMode.ON,
    inputs: Mapping[str, str | tuple[str, ...]] | None = None,
) -> str:
    return cache_key(
        spec, model=model, privacy_mode=privacy_mode, inputs=inputs or {"raw:pasted_text": "a"}
    )


def test_key_hashes_the_named_fields() -> None:
    inputs: dict[str, str | tuple[str, ...]] = {"raw:pasted_text": "a" * 64}
    expected = hashlib.sha256(
        canonical_json_bytes(
            {
                "step": "count",
                "version": 1,
                "prompt_hash": None,
                "model": "m1",
                "privacy_mode": PrivacyMode.ON,
                "inputs": inputs,
            }
        )
    ).hexdigest()
    assert cache_key(_spec(), model="m1", privacy_mode=PrivacyMode.ON, inputs=inputs) == expected


def test_key_changes_when_any_input_changes() -> None:
    base = _key(_spec())
    changes = (
        _key(_spec(name="other")),
        _key(_spec(version=2)),
        _key(_spec(prompt_hash=GOOD_HASH)),
        _key(_spec(), model="m2"),
        _key(_spec(), privacy_mode=PrivacyMode.OFF),
        _key(_spec(), inputs={"raw:pasted_text": "b"}),
        _key(_spec(), inputs={"raw:pasted_text": "a", "step:count": "c"}),
    )
    for changed in changes:
        assert changed != base


def test_key_changes_when_an_owner_file_changes(tmp_path: Path) -> None:
    words = tmp_path / "words.toml"
    words.write_text("a = 1\n", encoding="utf-8")
    spec = _spec(data_files=(words,))
    before = _key(spec)
    assert _key(spec) == before
    words.write_text("a = 2\n", encoding="utf-8")
    assert _key(spec) != before


def test_the_steps_that_read_owner_files_name_them() -> None:
    sent = sent_steps(
        source_name="developer-agreement.txt",
        reader=read_file,
        detector=NoDetector(),
    )
    named = {spec.name: [path.name for path in spec.data_files] for spec in sent}
    assert named["match"] == ["starter_keywords.toml"]
    assert named["text"] == ["panel.toml", "sample_lines.toml"]
    assert named["types"] == ["clause_types.toml"]


def test_null_and_empty_differ() -> None:
    spec = _spec()
    assert _key(spec, model=None) != _key(spec, model="")
    assert _key(spec) != _key(_spec(prompt_hash=GOOD_HASH))


def test_input_hashes_keep_save_order() -> None:
    spec = _spec(step_inputs=("count",))
    first = input_hashes(
        spec,
        {RawKind.PASTED_TEXT: (b"one", b"two")},
        {"count": b"x"},
    )
    assert first["raw:pasted_text"] == (
        hashlib.sha256(b"one").hexdigest(),
        hashlib.sha256(b"two").hexdigest(),
    )
    assert first["step:count"] == hashlib.sha256(b"x").hexdigest()
    swapped = input_hashes(
        spec,
        {RawKind.PASTED_TEXT: (b"two", b"one")},
        {"count": b"x"},
    )
    assert _key(spec, inputs=first) != _key(spec, inputs=swapped)


def test_spec_refuses_a_bad_name() -> None:
    with pytest.raises(ValueError, match="a step name is lower-case letters, digits and _"):
        _spec(name="Count")


def test_spec_refuses_version_0() -> None:
    with pytest.raises(ValueError, match="a step version is 1 or more"):
        _spec(version=0)


def test_spec_refuses_an_outside_shape() -> None:
    with pytest.raises(ValueError, match="a step's output is a shape exported"):
        _spec(output_shape=_Outside)


def test_spec_refuses_a_bad_prompt_hash() -> None:
    with pytest.raises(ValueError, match="a prompt hash is 64 lower-case hex digits"):
        _spec(prompt_hash="A" * 64)


def test_model_for_uses_the_step_model() -> None:
    settings = Settings(
        default_model="m1",
        step_models=(("echo", "m2"),),
        private_mode_default=True,
        send_why_notes=False,
        auto_delete_days=30,
        data_dir="unused",
        log_level="info",
    )
    assert model_for(settings, "echo") == "m2"
    assert model_for(settings, "count") == "m1"


def test_an_optional_raw_input_adds_no_hash_when_it_has_no_record() -> None:
    plain = _spec(step_inputs=("count",))
    optional = _spec(step_inputs=("count",), optional_raw_inputs=(RawKind.WHY_NOTES,))
    assert input_hashes(
        optional, {RawKind.PASTED_TEXT: (b"one",), RawKind.WHY_NOTES: ()}, {"count": b"x"}
    ) == input_hashes(plain, {RawKind.PASTED_TEXT: (b"one",)}, {"count": b"x"})


def test_an_optional_raw_input_is_hashed_when_it_has_a_record() -> None:
    optional = _spec(step_inputs=("count",), optional_raw_inputs=(RawKind.WHY_NOTES,))
    hashes = input_hashes(
        optional,
        {RawKind.PASTED_TEXT: (b"one",), RawKind.WHY_NOTES: (b"note",)},
        {"count": b"x"},
    )
    assert hashes["raw:why_notes"] == (hashlib.sha256(b"note").hexdigest(),)


def test_context_raw_inputs_are_hashed_only_with_a_notes_record() -> None:
    plain = _spec(step_inputs=("count",))
    context = _spec(
        step_inputs=("count",),
        optional_raw_inputs=(RawKind.WHY_NOTES,),
        context_raw_inputs=(RawKind.PARTY_DETAILS,),
    )
    without_notes = input_hashes(
        context, {RawKind.PASTED_TEXT: (b"one",), RawKind.PARTY_DETAILS: (b"p",)}, {"count": b"x"}
    )
    assert without_notes == input_hashes(plain, {RawKind.PASTED_TEXT: (b"one",)}, {"count": b"x"})
    with_notes = input_hashes(
        context,
        {
            RawKind.PASTED_TEXT: (b"one",),
            RawKind.WHY_NOTES: (b"n",),
            RawKind.PARTY_DETAILS: (b"p",),
        },
        {"count": b"x"},
    )
    assert with_notes["raw:party_details"] == (hashlib.sha256(b"p").hexdigest(),)
    changed_party = input_hashes(
        context,
        {
            RawKind.PASTED_TEXT: (b"one",),
            RawKind.WHY_NOTES: (b"n",),
            RawKind.PARTY_DETAILS: (b"q",),
        },
        {"count": b"x"},
    )
    assert with_notes != changed_party


def test_the_optional_prompt_hash_joins_the_key_only_with_a_notes_record() -> None:
    spec = _spec(
        step_inputs=("count",),
        optional_raw_inputs=(RawKind.WHY_NOTES,),
        optional_prompt_hash="a" * 64,
    )
    absent = input_hashes(spec, {RawKind.PASTED_TEXT: (b"one",)}, {"count": b"x"})
    assert "prompt:optional" not in absent
    present = input_hashes(
        spec, {RawKind.PASTED_TEXT: (b"one",), RawKind.WHY_NOTES: (b"n",)}, {"count": b"x"}
    )
    assert present["prompt:optional"] == "a" * 64


def test_only_the_text_step_reads_the_notes() -> None:
    sent = sent_steps(
        source_name="developer-agreement.txt",
        reader=read_file,
        detector=NoDetector(),
    )
    readers = {
        spec.name
        for spec in sent
        if RawKind.WHY_NOTES in (*spec.raw_inputs, *spec.optional_raw_inputs)
        or RawKind.WHY_NOTES in spec.context_raw_inputs
    }
    assert readers == {"text"}
    text = next(spec for spec in sent if spec.name == "text")
    assert text.optional_raw_inputs == (RawKind.WHY_NOTES,)
    assert text.context_raw_inputs == (RawKind.PARTY_DETAILS,)
    assert text.optional_prompt_hash == WORDS_NOTE_PROMPT.sha256
