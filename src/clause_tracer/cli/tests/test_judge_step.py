"""The judge step: its place and its wiring (S8-M6-T4)."""

from clause_tracer.checking.judging import JUDGE_PROMPT_HASH
from clause_tracer.cli.pipeline import NoDetector, sent_steps
from clause_tracer.cli.steps import StepSpec
from clause_tracer.core import RawKind
from clause_tracer.ingest import read_file


def _steps() -> tuple[StepSpec, ...]:
    return sent_steps(
        source_name="developer-agreement.txt",
        reader=read_file,
        detector=NoDetector(),
    )


def test_the_step_is_in_the_sent_steps_after_extract() -> None:
    names = [spec.name for spec in _steps()]
    assert names.index("judge") == names.index("extract") + 1


def test_the_step_names_its_prompts_and_inputs() -> None:
    spec = {spec.name: spec for spec in _steps()}["judge"]
    assert spec.version == 1
    assert spec.prompt_hash == JUDGE_PROMPT_HASH
    assert spec.prompt_steps == ("judge",)
    assert spec.raw_inputs == (RawKind.PLAYBOOK_SNAPSHOT,)
    assert spec.step_inputs == ("match", "sent_text", "split", "read", "anonymise")
