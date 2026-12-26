"""The engine lock: one engine per data folder (S6-M4-T8, Q-A1).

The lock is a file, `engine.lock`, held with an operating-system lock that
the system frees when the process dies. It is not a `sqlcipher3` locking
mode, so the store's connection settings do not change. Only "Delete
everything" deletes the file, after it let the lock go.
"""

import errno
import os
import sys
from pathlib import Path

from clause_tracer.core import EngineBusyError

LOCK_FILE_NAME = "engine.lock"

if sys.platform == "win32":
    import msvcrt

    def _lock(fd: int) -> None:
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            raise EngineBusyError() from None

    def _unlock(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _lock(fd: int) -> None:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            is_held = isinstance(error, BlockingIOError) or error.errno in (
                errno.EACCES,
                errno.EAGAIN,
            )
            if is_held:
                raise EngineBusyError() from None
            raise

    def _unlock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


class EngineLock:
    """Holds the engine lock of one data folder while it is open."""

    def __init__(self, data_dir: Path) -> None:
        self._path = data_dir / LOCK_FILE_NAME
        self._fd: int | None = None

    @property
    def held(self) -> bool:
        """True while this object holds the operating-system lock."""

        return self._fd is not None

    def __enter__(self) -> "EngineLock":
        fd = os.open(self._path, os.O_RDWR | os.O_CREAT, 0o600)
        os.lseek(fd, 0, os.SEEK_SET)
        try:
            _lock(fd)
        except (EngineBusyError, OSError):
            os.close(fd)
            raise
        self._fd = fd
        return self

    def __exit__(self, *args: object) -> None:
        if self._fd is None:
            return
        _unlock(self._fd)
        os.close(self._fd)
        self._fd = None
