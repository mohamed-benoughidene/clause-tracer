"""The composition root (S6-M4-T15)."""

import string
from datetime import timedelta

from clause_tracer.cli._wiring import (
    CancelFlag,
    SystemClock,
    build_cli_env,
    build_run_deps,
    new_record_id,
)
from clause_tracer.cli.runner import run_sent_review
from clause_tracer.cli.tests.steps_for_tests import (
    NOW,
    TEXT,
    CountingClient,
    RecordingSink,
    count_step,
    echo_step,
    make_row,
    never_cancelled,
)
from clause_tracer.core import (
    InMemoryReviewStore,
    RawKind,
    RawRecord,
    RecordId,
    ReviewId,
    ReviewStatus,
    Settings,
)

REVIEW = ReviewId("review-1")


def test_system_clock_is_utc() -> None:
    now = SystemClock().now()
    assert now.tzinfo is not None
    assert now.utcoffset() == timedelta(0)


def test_cancel_flag() -> None:
    flag = CancelFlag()
    assert flag() is False
    flag.set()
    assert flag() is True


def test_record_ids_are_new() -> None:
    first = new_record_id()
    second = new_record_id()
    assert first != second
    assert len(first) == 32
    assert set(first) <= set(string.hexdigits)


def test_built_deps_run_the_stand_in_step() -> None:
    store = InMemoryReviewStore()
    store.create_review(make_row("review-1"))
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-1"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.PASTED_TEXT,
            payload=TEXT,
            saved_at=NOW,
        )
    )
    store.set_status(REVIEW, ReviewStatus.RUNNING, NOW)
    settings = Settings(
        default_model="m1",
        step_models=(),
        private_mode_default=True,
        send_why_notes=False,
        auto_delete_days=30,
        data_dir="unused",
        log_level="info",
    )
    deps = build_run_deps(
        store=store,
        settings=settings,
        events=RecordingSink(),
        ai_client=CountingClient(),
    )
    result = run_sent_review(REVIEW, [count_step(), echo_step()], deps, never_cancelled)
    assert result.status is ReviewStatus.READY_TO_CHECK


def test_build_cli_env_holds_the_presidio_detector() -> None:
    from clause_tracer.adapters.presidio import IDENTITY

    env = build_cli_env()

    assert type(env.detector).__name__ == "PresidioDetector"
    assert env.detector_name == IDENTITY
