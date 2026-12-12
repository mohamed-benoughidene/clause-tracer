"""The stage 7 promise: the confirmed privacy list never drifts (S7-M4-T6)."""

from pathlib import Path

import clause_tracer.ingest
from clause_tracer.adapters.keyring import InMemoryPasswordBackend
from clause_tracer.adapters.storage.codec import decode
from clause_tracer.cli._wiring import CancelFlag
from clause_tracer.cli.commands import privacy, resume, review, send
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.tests.detectors_for_tests import CountingDetector, FailingDetector
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.cli.tests.steps_for_tests import CountingClient, echo_step
from clause_tracer.core import (
    PiiSource,
    PiiSuggestion,
    PlaceholderEntity,
    PlaceholderKind,
    PlaceholderText,
    RawKind,
    ReviewId,
    ReviewStatus,
    Span,
)
from clause_tracer.ingest import read_file

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
KARIM = "Karim Benali"


def _plant_karim(text: str) -> tuple[PiiSuggestion, ...]:
    start = text.index(KARIM)
    return (
        PiiSuggestion(
            span=Span(start=start, end=start + len(KARIM)),
            kind=PlaceholderKind.PERSON,
            source=PiiSource.NER,
        ),
    )


def _latest_id(env: CliEnv) -> ReviewId:
    with open_engine(env) as engine:
        return engine.store.list_reviews()[-1]


def test_swapped_detector_changes_nothing_after_confirm(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    first = CountingDetector(_plant_karim)
    env = make_env(
        tmp_path,
        backend=backend,
        detector=first,
        detector_name="a",
        extra_steps=(echo_step(),),
        ai_client=CountingClient(),
    )
    assert review(env, input_path=SAMPLE_CONTRACT, playbook_path=None) is ExitCode.OK
    review_id = _latest_id(env)
    type_one_party(env, review_id)
    assert privacy(env, review_id=review_id, confirm=True) is ExitCode.OK

    later = make_env(
        tmp_path,
        backend=backend,
        detector=FailingDetector(),
        detector_name="b",
        extra_steps=(echo_step(),),
        ai_client=CountingClient(),
    )
    assert send(later, review_id=review_id) is ExitCode.OK

    assert len(first.digests) == 1
    with open_engine(later) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.READY_TO_CHECK
        derived = engine.store.load_latest_derived(review_id, "anonymise")
        assert derived is not None
        sent = decode(derived.output, PlaceholderText, part="derived")
        assert "Person 1" in sent.text
        assert KARIM not in sent.text
        confirmed = decode(
            engine.store.load_raw(review_id, RawKind.CONFIRMED_PLACEHOLDERS)[-1].payload,
            tuple[PlaceholderEntity, ...],
            part="confirmed_placeholders",
        )
        source = read_file(
            engine.store.load_raw(review_id, RawKind.SOURCE_FILE)[0].payload,
            name="developer-agreement.txt",
        )
    person = next(entity for entity in confirmed if entity.kind is PlaceholderKind.PERSON)
    assert source.text[person.spans[0].start : person.spans[0].end] == KARIM


def test_resume_asks_no_detector(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    first = CountingDetector(_plant_karim)
    flag = CancelFlag()
    client = CountingClient()
    client.on_call = lambda number: flag.set()
    env = make_env(
        tmp_path,
        backend=backend,
        detector=first,
        detector_name="a",
        extra_steps=(echo_step(),),
        ai_client=client,
        cancel_flag=flag,
    )
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=None)
    review_id = _latest_id(env)
    type_one_party(env, review_id)
    privacy(env, review_id=review_id, confirm=True)
    assert send(env, review_id=review_id) is ExitCode.INTERRUPTED

    later = CountingDetector(_plant_karim)
    resumed = make_env(
        tmp_path,
        backend=backend,
        detector=later,
        detector_name="a",
        extra_steps=(echo_step(),),
        ai_client=CountingClient(),
    )
    assert resume(resumed, review_id=review_id) is ExitCode.OK

    assert later.digests == []
    with open_engine(resumed) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.READY_TO_CHECK
