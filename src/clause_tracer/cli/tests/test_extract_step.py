"""The extract step: its place and its wiring (S8-M5-T3)."""

from clause_tracer.checking.extraction import EXTRACT_PROMPT_HASH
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


def test_the_step_is_in_the_sent_steps_after_match() -> None:
    names = [spec.name for spec in _steps()]
    assert names.index("extract") == names.index("match") + 1


def test_the_step_names_its_prompts_and_inputs() -> None:
    spec = {spec.name: spec for spec in _steps()}["extract"]
    assert spec.version == 2
    assert spec.prompt_hash == EXTRACT_PROMPT_HASH
    assert spec.prompt_steps == ("extract", "governing_law")
    assert spec.raw_inputs == (RawKind.PLAYBOOK_SNAPSHOT,)
    assert spec.step_inputs == ("match", "sent_text", "split", "read", "anonymise")
