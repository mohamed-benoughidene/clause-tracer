"""Logs and the "Copy error details" text (S6-M4-T14, Q-B3)."""

import errno
import io
import logging
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from clause_tracer.cli import logs
from clause_tracer.cli.events import Event, StepStarted
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.logs import (
    LOG_BACKUPS,
    LOG_DIR_NAME,
    LOG_FILE_NAME,
    close_log,
    error_details,
    is_closed_output,
    log_error,
    log_event,
    open_log,
    report_error,
)
from clause_tracer.core import NoCreditError, ReviewCancelled, ReviewId, StorageCorruptError


@pytest.fixture
def logger(tmp_path: Path) -> Iterator[logging.Logger]:
    opened = open_log(tmp_path, "info")
    try:
        yield opened
    finally:
        close_log(opened)


def _event(*, number: int = 1) -> Event:
    return StepStarted(review_id=ReviewId("review-1"), step="count", index=number, total=1)


def _log_text(tmp_path: Path) -> str:
    return "\n".join(
        path.read_text(encoding="utf-8") for path in sorted((tmp_path / LOG_DIR_NAME).iterdir())
    )


def test_log_lives_in_the_data_folder(tmp_path: Path, logger: logging.Logger) -> None:
    log_event(logger, _event())
    assert (tmp_path / LOG_DIR_NAME / LOG_FILE_NAME).is_file()


def test_log_rotates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(logs, "LOG_MAX_BYTES", 200)
    opened = open_log(tmp_path, "info")
    try:
        for number in range(50):
            log_event(opened, _event(number=number))
    finally:
        close_log(opened)
    log_dir = tmp_path / LOG_DIR_NAME
    assert (log_dir / f"{LOG_FILE_NAME}.1").exists()
    assert len(list(log_dir.iterdir())) <= LOG_BACKUPS + 1


def test_error_entry_holds_codes_only(tmp_path: Path, logger: logging.Logger) -> None:
    log_error(
        logger,
        error=RuntimeError("Heron9Canary"),
        exit_code=ExitCode.BUG,
        review_id=None,
        step=None,
    )
    text = _log_text(tmp_path)
    assert "code=internal class=RuntimeError exit=1" in text
    assert "Heron9Canary" not in text


def test_error_details_text() -> None:
    assert error_details(version="0.0.0", step=None, code="internal") == (
        "Clause Tracer 0.0.0\nStep: none\nCode: internal"
    )


def test_report_error_prints_words_details_and_logs(tmp_path: Path, logger: logging.Logger) -> None:
    stream = io.StringIO()
    exit_code = report_error(
        StorageCorruptError({"part": "database"}),
        stream=stream,
        logger=logger,
        version="0.0.0",
        values={},
        step=None,
    )
    printed = stream.getvalue()
    assert exit_code is ExitCode.LOCAL
    assert "The review store on this computer can’t be read." in printed
    assert "Code: storage_corrupt" in printed
    assert "Step: none" in printed
    lines = [line for line in _log_text(tmp_path).splitlines() if line]
    assert len(lines) == 1
    assert "code=storage_corrupt class=StorageCorruptError exit=5" in lines[0]


def test_report_error_for_a_model_service_code_uses_its_words() -> None:
    stream = io.StringIO()
    exit_code = report_error(
        NoCreditError(),
        stream=stream,
        logger=None,
        version="0.0.0",
        values={"id": "review-1", "n": 3},
        step=None,
    )
    assert exit_code is ExitCode.MODEL_SERVICE
    assert "Your OpenRouter credit ran out at step 3." in stream.getvalue()
    assert "fault in the app" not in stream.getvalue()


def test_interrupt_prints_no_details(tmp_path: Path, logger: logging.Logger) -> None:
    stream = io.StringIO()
    exit_code = report_error(
        ReviewCancelled(),
        stream=stream,
        logger=logger,
        version="0.0.0",
        values={"id": "review-1", "n": 2},
    )
    printed = stream.getvalue()
    assert exit_code is ExitCode.INTERRUPTED
    assert "Review review-1 stopped at step 2." in printed
    assert "Code: review_cancelled" in printed
    assert "Step:" not in printed


def test_is_closed_output() -> None:
    assert is_closed_output(BrokenPipeError())
    assert is_closed_output(OSError(errno.EINVAL, "x")) is (sys.platform == "win32")
    assert not is_closed_output(OSError(errno.ENOSPC, "x"))
    assert not is_closed_output(RuntimeError())


def test_no_log_before_settings() -> None:
    stream = io.StringIO()
    exit_code = report_error(RuntimeError(), stream=stream, logger=None, version="0.0.0", values={})
    assert exit_code is ExitCode.BUG
    assert "Step: none" in stream.getvalue()
