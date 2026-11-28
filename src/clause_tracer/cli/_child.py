"""The child process: read one file under limits (S5-M2-T6, S5-M4-T11).

Only the standard library and `_limits` are imported at the top. The
libraries that `ingest` loads are imported inside `main`, after
`apply_limits` has run, so their memory counts against the limit (system
design 15.5: the limit is the child's first action).

The page budget is a clock here and nowhere in `ingest`: a daemon thread
watches the page that the reader reports through `on_page`, and ends the
process with a named reply when that page runs over its budget.
"""

import argparse
import os
import sys
import threading
import time
from collections.abc import Sequence
from typing import BinaryIO

from clause_tracer.cli._limits import apply_limits
from clause_tracer.cli.child_limits import PAGE_BUDGET_S

WATCHDOG_TICK_S = 0.1
# [Assumption] system design 8.4: fine enough for a budget of seconds.


class _PageWatchdog:
    """End the child when one page runs longer than the budget."""

    def __init__(self, budget_s: float, target: BinaryIO) -> None:
        self._budget_s = budget_s
        self._target = target
        self._lock = threading.Lock()
        self._page: int | None = None
        self._started = 0.0
        self._stopped = threading.Event()
        self._has_thread = False
        self._thread = threading.Thread(target=self._run, daemon=True)

    def on_page(self, number: int | None) -> None:
        """Start the clock for a page, or stop the watchdog after the last."""
        if number is None:
            self.stop()
            return
        with self._lock:
            self._page = number
            self._started = time.monotonic()
            first = not self._has_thread
            self._has_thread = True
        if first:
            self._thread.start()

    def stop(self) -> None:
        """Stop the clock and wait, briefly, for the watching thread to end."""
        with self._lock:
            self._stopped.set()
            has_thread = self._has_thread
        if has_thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1.0)

    def _run(self) -> None:
        while not self._stopped.wait(WATCHDOG_TICK_S):
            with self._lock:
                page = self._page
                started = self._started
            if page is None or self._stopped.is_set():
                continue
            if time.monotonic() - started <= self._budget_s:
                continue
            if self._report(page):
                return

    def _report(self, page: int) -> bool:
        """End the child for a page that is over budget, unless it has moved on.

        Returns True when the reply was written and the process ended, and
        False when the page moved on, its budget still holds, or the
        watchdog has stopped.
        """
        with self._lock:
            has_moved_on = self._page != page
            is_within_budget = time.monotonic() - self._started <= self._budget_s
            if self._stopped.is_set() or has_moved_on or is_within_budget:
                return False
            from clause_tracer.cli.child_reply import ChildFailed, encode_child_reply

            reply = ChildFailed(
                code="unreadable_file",
                context={"reason": "page_too_slow", "page": page},
            )
            self._target.write(encode_child_reply(reply))
            self._target.flush()
            os._exit(0)
            return True


def main(
    argv: Sequence[str] | None = None,
    *,
    stdin: BinaryIO | None = None,
    stdout: BinaryIO | None = None,
) -> int:
    """Read one file and write one reply."""
    parser = argparse.ArgumentParser(prog="clause-tracer-child")
    parser.add_argument("--memory-bytes", type=int, required=True)
    parser.add_argument("--name", type=str, required=True)
    parser.add_argument("--page-budget-s", type=float, default=PAGE_BUDGET_S)
    args = parser.parse_args(argv)

    apply_limits(args.memory_bytes)

    from clause_tracer.cli.child_reply import ChildDone, ChildFailed, encode_child_reply
    from clause_tracer.core import InputError
    from clause_tracer.ingest import read_file
    from clause_tracer.ingest.limits import MAX_FILE_BYTES

    source = stdin if stdin is not None else sys.stdin.buffer
    target = stdout if stdout is not None else sys.stdout.buffer
    data = source.read(MAX_FILE_BYTES + 1)
    watchdog = _PageWatchdog(args.page_budget_s, target)

    try:
        try:
            document = read_file(data, name=args.name, on_page=watchdog.on_page)
        finally:
            watchdog.stop()
    except InputError as error:
        target.write(encode_child_reply(ChildFailed(code=error.code, context=dict(error.context))))
        return 0
    except MemoryError:
        target.write(
            encode_child_reply(ChildFailed(code="unreadable_file", context={"reason": "memory"}))
        )
        return 0

    try:
        reply = encode_child_reply(ChildDone(document=document))
    except ValueError:
        target.write(
            encode_child_reply(
                ChildFailed(
                    code="unreadable_file",
                    context={"reason": "child_reply_unencodable"},
                )
            )
        )
        return 0

    target.write(reply)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
