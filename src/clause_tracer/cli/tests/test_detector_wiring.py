"""The recorded detector is wired into the commands (S7-M4-T2)."""

from pathlib import Path

import clause_tracer.ingest
from clause_tracer.adapters.keyring import InMemoryPasswordBackend
from clause_tracer.cli.__main__ import main
from clause_tracer.cli.commands import privacy, review, send
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.tests.detectors_for_tests import CountingDetector, FailingDetector
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.cli.tests.steps_for_tests import CountingClient, echo_step
from clause_tracer.core import (
    PiiSource,
    PiiSuggestion,
    PlaceholderKind,
    RawKind,
    ReviewId,
    ReviewStatus,
    Span,
)

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
NAME = "presidio-test"


def _planted(_: str) -> tuple[PiiSuggestion, ...]:
    return (
        PiiSuggestion(span=Span(start=0, end=5), kind=PlaceholderKind.PERSON, source=PiiSource.NER),
    )


def _latest_id(env: CliEnv) -> ReviewId:
    with open_engine(env) as engine:
        return engine.store.list_reviews()[-1]


def test_no_detector_saves_no_findings_record(tmp_path: Path) -> None:
    env = make_env(tmp_path)

    assert review(env, input_path=SAMPLE_CONTRACT, playbook_path=None) is ExitCode.OK

    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[0]
        assert engine.store.load_raw(review_id, RawKind.DETECTOR_FINDINGS) == ()


def test_review_saves_the_findings_once(tmp_path: Path) -> None:
    detector = CountingDetector(_planted)
    env = make_env(tmp_path, detector=detector, detector_name=NAME)

    assert review(env, input_path=SAMPLE_CONTRACT, playbook_path=None) is ExitCode.OK

    assert len(detector.digests) == 1
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[0]
        assert len(engine.store.load_raw(review_id, RawKind.DETECTOR_FINDINGS)) == 1


def test_privacy_and_send_add_no_call(tmp_path: Path) -> None:
    detector = CountingDetector(_planted)
    env = make_env(
        tmp_path,
        detector=detector,
        detector_name=NAME,
        extra_steps=(echo_step(),),
        ai_client=CountingClient(),
    )
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=None)
    review_id = _latest_id(env)

    type_one_party(env, review_id)
    assert privacy(env, review_id=review_id, confirm=True) is ExitCode.OK
    assert send(env, review_id=review_id) is ExitCode.OK

    assert len(detector.digests) == 1
    with open_engine(env) as engine:
        assert len(engine.store.load_raw(review_id, RawKind.DETECTOR_FINDINGS)) == 1


def test_privacy_finishes_a_draft_whose_detector_failed(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    failing = make_env(
        tmp_path, backend=backend, detector=FailingDetector(), detector_name="failing"
    )

    assert main(["review", "--input", str(SAMPLE_CONTRACT)], env=failing) == ExitCode.LOCAL

    with open_engine(failing) as engine:
        review_id = engine.store.list_reviews()[0]
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.DRAFT

    detector = CountingDetector(_planted)
    working = make_env(tmp_path, backend=backend, detector=detector, detector_name=NAME)

    assert privacy(working, review_id=review_id, confirm=False) is ExitCode.OK
    assert len(detector.digests) == 1
