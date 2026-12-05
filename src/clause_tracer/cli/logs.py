"""Logs, "Copy error details" and what they may hold (S6-M4-T14, Q-B3).

A log line and the "Copy error details" text hold codes, class names, ids,
counts and costs. They never hold an error's message, its context or a
traceback, because a contract's text can reach all three (Spec 8.3).
"""

import errno
import logging
import sys
from collections.abc import Mapping
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import TextIO

from clause_tracer.cli.events import Event, event_json
from clause_tracer.cli.exit_codes import ExitCode, exit_code_for
from clause_tracer.cli.words import message_line, shown_code, words_key
from clause_tracer.core import ReviewId

LOG_DIR_NAME = "logs"
LOG_FILE_NAME = "clause-tracer.log"
LOG_MAX_BYTES = 1_000_000  # [Assumption]
LOG_BACKUPS = 3  # [Assumption]
LOGGER_NAME = "clause_tracer"


def open_log(data_dir: Path, level: str) -> logging.Logger:
    """Open the rotating log of one data folder, and return its logger."""

    log_dir = data_dir / LOG_DIR_NAME
    log_dir.mkdir(mode=0o700, exist_ok=True)
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    logger.propagate = False
    logger.setLevel(level.upper())
    handler = RotatingFileHandler(
        log_dir / LOG_FILE_NAME,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUPS,
        encoding="utf-8",
        delay=True,
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    return logger


def close_log(logger: logging.Logger) -> None:
    """Close every handler of the logger. Every test that opens a log closes it."""

    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


def is_closed_output(error: BaseException) -> bool:
    """True when a write failed because the reader of the output has gone."""

    if isinstance(error, BrokenPipeError):
        return True
    is_windows = sys.platform == "win32"
    return is_windows and isinstance(error, OSError) and error.errno == errno.EINVAL


def log_event(logger: logging.Logger, event: Event) -> None:
    """Write one event line to the log."""

    logger.info("%s", event_json(event))


def log_error(
    logger: logging.Logger,
    *,
    error: BaseException,
    exit_code: ExitCode,
    review_id: ReviewId | None,
    step: str | None,
) -> None:
    """Write one error line: its code, class, exit code and ids, and nothing else."""

    logger.error(
        "error code=%s class=%s exit=%d review=%s step=%s",
        shown_code(*words_key(error)),
        type(error).__name__,
        int(exit_code),
        review_id or "-",
        step or "-",
    )


def error_details(*, version: str, step: str | None, code: str) -> str:
    """The "Copy error details" text: the app version, the step and the code only."""

    return f"Clause Tracer {version}\nStep: {step or 'none'}\nCode: {code}"


def report_error(
    error: BaseException,
    *,
    stream: TextIO,
    logger: logging.Logger | None,
    version: str,
    values: Mapping[str, str | int],
    review_id: ReviewId | None = None,
    step: str | None = None,
    draft: bool = False,
) -> ExitCode:
    """Print one error's words, add details when they help, log it, and return its exit code."""

    exit_code = exit_code_for(error)
    key, variant = words_key(error, draft=draft)
    stream.write(message_line(key, variant, values) + "\n")
    if exit_code in (ExitCode.BUG, ExitCode.INPUT_FILE, ExitCode.MODEL_SERVICE, ExitCode.LOCAL):
        stream.write(
            "\n" + error_details(version=version, step=step, code=shown_code(key, variant))
        )
        stream.write("\n")
    if logger is not None:
        log_error(logger, error=error, exit_code=exit_code, review_id=review_id, step=step)
    return exit_code
