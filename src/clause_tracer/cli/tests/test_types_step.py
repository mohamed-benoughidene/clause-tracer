"""The types step: its place and its wiring (S8-M6-T6)."""

from clause_tracer.checking.clause_types import CLAUSE_TYPE_PROMPT_HASH
from clause_tracer.cli.pipeline import NoDetector, sent_steps
from clause_tracer.cli.steps import StepSpec
from clause_tracer.ingest import read_file


def _steps() -> tuple[StepSpec, ...]:
    return sent_steps(
        source_name="developer-agreement.txt",
        reader=read_file,
        detector=NoDetector(),
    )


def test_the_step_is_in_the_sent_steps_after_text() -> None:
    names = [spec.name for spec in _steps()]
    assert names.index("types") == names.index("text") + 1


def test_the_step_names_its_prompts_and_inputs() -> None:
    spec = {spec.name: spec for spec in _steps()}["types"]
    assert spec.version == 2
    assert spec.prompt_hash == CLAUSE_TYPE_PROMPT_HASH
    assert spec.prompt_steps == ("clause_type",)
    assert spec.raw_inputs == ()
    assert spec.step_inputs == (
        "match",
        "extract",
        "sent_text",
        "split",
        "read",
        "anonymise",
    )
