"""Leaks in the logs and the error details (S6-M4-T14, testing strategy 8)."""

import dataclasses
import io
import json
from pathlib import Path
from typing import cast

import clause_tracer.ingest
from clause_tracer.cli.__main__ import main
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.events import Event, stream_sink
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.logs import close_log, log_event, open_log, report_error
from clause_tracer.cli.runner import run_sent_review
from clause_tracer.cli.steps import StepCall, StepSpec
from clause_tracer.cli.tests.detectors_for_tests import FailingDetector
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.cli.tests.steps_for_tests import (
    NOW,
    CountingClient,
    echo_step,
    make_deps,
    make_row,
)
from clause_tracer.core import (
    InMemoryReviewStore,
    NoCreditError,
    RawKind,
    RawRecord,
    RecordId,
    ReviewCancelled,
    ReviewId,
    ReviewStatus,
    Wording,
)

REVIEW_NAME_CANARY = "Osprey4Canary"
CONTRACT_CANARY = "Kestrel7Canary"
ERROR_CANARY = "Heron9Canary"
CANCELLED_REVIEW = ReviewId("review-1")
SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
PLAYBOOK_CANARIES = (
    "Plover1Canary",
    "Plover2Canary",
    "Plover3Canary",
    "Plover4Canary",
    "Plover5Canary",
    "Plover6Canary",
    "Plover7Canary",
    "Plover8Canary",
)


def _sent_review(store: InMemoryReviewStore, review_id: ReviewId) -> None:
    store.create_review(make_row(str(review_id), name=REVIEW_NAME_CANARY))
    store.save_raw(
        RawRecord(
            record_id=RecordId(f"raw-{review_id}"),
            schema_version=1,
            review_id=review_id,
            kind=RawKind.PASTED_TEXT,
            payload=CONTRACT_CANARY.encode(),
            saved_at=NOW,
        )
    )
    store.set_status(review_id, ReviewStatus.RUNNING, NOW)


def _failing_step() -> StepSpec:
    def run(call: StepCall) -> object:
        raise RuntimeError(f"{ERROR_CANARY} {CONTRACT_CANARY}")

    return StepSpec(
        name="fail",
        version=1,
        output_shape=Wording,
        output_many=False,
        prompt_hash=None,
        raw_inputs=(),
        step_inputs=(),
        run=run,
    )


def _joined_log(tmp_path: Path, events: io.StringIO, errors: io.StringIO) -> str:
    log_text = "\n".join(
        path.read_text(encoding="utf-8") for path in sorted((tmp_path / "logs").iterdir())
    )
    return log_text + events.getvalue() + errors.getvalue()


def _squeezed(text: str) -> str:
    return "".join(text.split())


def test_no_contract_or_error_text_reaches_the_logs(tmp_path: Path) -> None:
    store = InMemoryReviewStore()
    counter = iter(range(1, 1_000_000))

    def next_record_id() -> RecordId:
        return RecordId(f"rec-{next(counter)}")

    event_stream = io.StringIO()
    to_stream = stream_sink(event_stream)
    logger = open_log(tmp_path, "info")

    def sink(event: Event) -> None:
        to_stream(event)
        log_event(logger, event)

    try:
        _sent_review(store, ReviewId("review-2"))
        deps = dataclasses.replace(make_deps(store, events=sink), new_record_id=next_record_id)
        failed = run_sent_review(ReviewId("review-2"), [_failing_step()], deps, lambda: False)

        _sent_review(store, ReviewId("review-3"))
        client = CountingClient()
        client.fail_at = {1: NoCreditError({"step": "echo"})}
        interrupted = run_sent_review(
            ReviewId("review-3"),
            [echo_step(parts=1)],
            dataclasses.replace(deps, ai_client=client),
            lambda: False,
        )

        _sent_review(store, CANCELLED_REVIEW)
        cancelled = {"value": False}
        cancelling_client = CountingClient()
        cancelling_client.on_call = lambda number: cancelled.__setitem__("value", number == 1)
        stopped = run_sent_review(
            CANCELLED_REVIEW,
            [echo_step(parts=2)],
            dataclasses.replace(deps, ai_client=cancelling_client),
            lambda: cancelled["value"],
        )

        errors = io.StringIO()
        report_error(failed.error, stream=errors, logger=logger, version="0.0.0", values={})
        report_error(
            stopped.error,
            stream=errors,
            logger=logger,
            version="0.0.0",
            values={"id": str(CANCELLED_REVIEW), "n": 2},
        )
    finally:
        close_log(logger)

    assert isinstance(failed.error, RuntimeError)
    assert isinstance(interrupted.error, NoCreditError)
    assert isinstance(stopped.error, ReviewCancelled)

    joined = _joined_log(tmp_path, event_stream, errors)
    for canary in (REVIEW_NAME_CANARY, CONTRACT_CANARY, ERROR_CANARY):
        assert canary.casefold() not in joined.casefold()
        assert canary.casefold() not in _squeezed(joined).casefold()

    raw = store.load_raw(CANCELLED_REVIEW, RawKind.PASTED_TEXT)
    assert raw[0].payload == CONTRACT_CANARY.encode()
    assert "review-1" in joined
    assert "code=internal" in joined


def _canary_playbook(*, why_note: str | None) -> dict[str, object]:
    name, side, topic, question, preferred, acceptable, walk_away, _ = PLAYBOOK_CANARIES
    words: dict[str, object] = {
        "type": "words",
        "id": "2",
        "topic": topic,
        "preferred": preferred,
        "acceptable": acceptable,
        "walk_away": walk_away,
        "missing_level": "unsure",
    }
    if why_note is not None:
        words["why_note"] = why_note
    yes_no: dict[str, object] = {
        "type": "yes_no",
        "id": "1",
        "topic": topic,
        "question": question,
        "yes_level": "preferred",
        "no_level": "walk_away",
        "missing_level": "walk_away",
    }
    return {
        "format": "clause-tracer-playbook",
        "version": 1,
        "name": name,
        "side": side,
        "positions": [yes_no, words],
    }


def test_no_playbook_text_reaches_the_logs(tmp_path: Path) -> None:
    good = tmp_path / "good.ctplaybook"
    good.write_text(json.dumps(_canary_playbook(why_note=None)), encoding="utf-8")
    refused = tmp_path / "refused.ctplaybook"
    refused.write_text(
        json.dumps(_canary_playbook(why_note=PLAYBOOK_CANARIES[-1])), encoding="utf-8"
    )
    env = make_env(tmp_path, ai_client=CountingClient())

    review_args = ["review", "--input", str(SAMPLE_CONTRACT), "--playbook"]
    assert main([*review_args, str(refused)], env=env) == ExitCode.INPUT_FILE
    assert main([*review_args, str(good)], env=env) == 0
    with open_engine(env) as engine:
        review_id = str(engine.store.list_reviews()[0])
        stored = [playbook.name for playbook in engine.store.list_playbooks()]
    type_one_party(env, ReviewId(review_id))
    assert main(["privacy", "--review", review_id, "--confirm"], env=env) == 0
    assert main(["send", "--review", review_id], env=env) == 0

    assert "playbook_format:why_notes" in cast(io.StringIO, env.stderr).getvalue()
    assert PLAYBOOK_CANARIES[0] in stored
    assert PLAYBOOK_CANARIES[0] in cast(io.StringIO, env.stdout).getvalue()
    errors = cast(io.StringIO, env.stderr).getvalue()
    log_text = "\n".join(
        path.read_text(encoding="utf-8") for path in sorted((tmp_path / "data" / "logs").iterdir())
    )
    assert review_id in log_text
    joined = log_text + errors
    for canary in PLAYBOOK_CANARIES:
        assert canary.casefold() not in joined.casefold()
        assert canary.casefold() not in _squeezed(joined).casefold()


def test_detector_failure_leaks_no_contract_text(tmp_path: Path) -> None:
    contract = tmp_path / "contract.txt"
    contract.write_text(f"Karim Benali signs this Agreement. {CONTRACT_CANARY}\n", encoding="utf-8")
    env = make_env(tmp_path, detector=FailingDetector(), detector_name="failing")

    assert main(["review", "--input", str(contract)], env=env) == ExitCode.LOCAL

    errors = cast(io.StringIO, env.stderr).getvalue()
    output = cast(io.StringIO, env.stdout).getvalue()
    log_text = "\n".join(
        path.read_text(encoding="utf-8") for path in sorted((tmp_path / "data" / "logs").iterdir())
    )
    joined = log_text + output + errors
    assert CONTRACT_CANARY.casefold() not in joined.casefold()
    assert CONTRACT_CANARY.casefold() not in _squeezed(joined).casefold()
    assert "detector_failed" in joined

    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[0]
        raw = engine.store.load_raw(review_id, RawKind.SOURCE_FILE)
    assert CONTRACT_CANARY.encode() in raw[0].payload
