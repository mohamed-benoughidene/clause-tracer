"""The exit codes of the command line (S6-M4-T6, system design 6.2).

The command line maps every error to one exit code: the code says what
the user can do next, and the words that go with it come from ux-copy
4.19.
"""

from enum import IntEnum

from clause_tracer.core import (
    DuplicateRecordError,
    InputError,
    LocalError,
    ModelServiceError,
    ReviewCancelled,
    ReviewNotFoundError,
    StarterPlaybookError,
)


class ExitCode(IntEnum):
    """What the command line returns to the shell (I12)."""

    OK = 0
    BUG = 1
    USAGE = 2
    INPUT_FILE = 3
    MODEL_SERVICE = 4
    LOCAL = 5
    INTERRUPTED = 6


def exit_code_for(error: BaseException) -> ExitCode:
    """The exit code of one error, by the owner's table of 3 Dec 2026."""

    if isinstance(error, ReviewCancelled):
        return ExitCode.INTERRUPTED
    if isinstance(error, ModelServiceError):
        return ExitCode.MODEL_SERVICE
    if isinstance(error, InputError):
        return ExitCode.INPUT_FILE
    if isinstance(error, ReviewNotFoundError):
        return ExitCode.USAGE
    if isinstance(error, (StarterPlaybookError, DuplicateRecordError)):
        return ExitCode.BUG
    if isinstance(error, LocalError):
        return ExitCode.LOCAL
    return ExitCode.BUG
