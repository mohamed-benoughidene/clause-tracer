"""Write a report file without leaving half a file (S11-M6-T3).

Input:   a path, the PDF bytes and the `force` switch.
Output:  the file at the path, readable by its owner only on a system that has file modes.
Effects: writes one temporary file in the folder of the path, then renames it.
"""

import contextlib
import os
import tempfile
from pathlib import Path

from clause_tracer.cli.refusals import CommandRefused


def write_report_file(path: Path, data: bytes, *, force: bool) -> None:
    """Save the bytes at the path.

    Raises:  CommandRefused("report_folder_missing") when the folder does not exist;
             CommandRefused("report_exists") when the file exists and `force` is false.
    The bytes go to a temporary file in the same folder first, and the rename
    replaces the target in one step, so a stop in the middle leaves the old file
    or no file, never a cut one (the temporary file is removed on a fault).
    """

    folder = path.parent
    if not folder.is_dir():
        raise CommandRefused("report_folder_missing", {"folder": str(folder)})
    if path.exists() and not force:
        raise CommandRefused("report_exists", {"file": str(path)})
    descriptor, temporary_name = tempfile.mkstemp(dir=folder, prefix=".report-", suffix=".part")
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            temporary.unlink()
        raise
