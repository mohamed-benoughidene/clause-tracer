"""The spend guard of a paid run (S9-M6-T2).

It wraps an `AiClient`. Before each try of each call it checks the two limits
and writes a hold; after a reply it replaces the hold with the cost the reply
reports. The app shows no money figure (owner, 12 Dec 2026): the total lives in
a file outside the repo, and only the paid tool may read it. A reply with no
cost stops the run. A try with no reply keeps its hold, which is the dearest
reply of the run, and 1 cent at least (owner, 12 Dec 2026, questions 35 and 38).
"""

import json
import os
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from pathlib import Path

from clause_tracer.core import (
    AiClient,
    AiReply,
    AiRequest,
    NoCostReportedError,
    SpendLedgerError,
    SpendLimitReachedError,
    SpendLimits,
    cache_key,
    failed_call_cost,
    limit_reached,
)


class SpendLedger:
    """The running total of every paid run, in one small file outside the repo."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def total(self) -> Decimal:
        """The total spent so far; a missing file is a total of zero."""

        try:
            text = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return Decimal("0")
        except OSError:
            raise SpendLedgerError({"part": "read"}) from None
        try:
            value = Decimal(str(json.loads(text)["total_usd"]))
        except (ValueError, KeyError, TypeError, InvalidOperation):
            raise SpendLedgerError({"part": "format"}) from None
        if not value.is_finite() or value < 0:
            raise SpendLedgerError({"part": "format"})
        return value

    def add(self, amount: Decimal) -> Decimal:
        """Add one amount and save the new total at once; return the total."""

        new_total = self.total() + amount
        temporary = self._path.with_name(self._path.name + ".tmp")
        try:
            self._path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            temporary.write_text(json.dumps({"total_usd": str(new_total)}), encoding="utf-8")
            os.replace(temporary, self._path)
        except OSError:
            raise SpendLedgerError({"part": "write"}) from None
        return new_total


class SpendGuard:
    """An `AiClient` that stops a paid run at its limits.

    The client inside it calls `before_attempt` before every request, retries
    included. At that moment the guard checks both limits and writes a hold to
    the file: the dearest reply of the run, and 1 cent at least. When a reply
    comes, the hold of its last try is replaced by the reported cost. The same is
    done for a failed try whose answer names a cost. A failed try with no named
    cost keeps its hold, so a billed timeout is never left out, and a process
    that stops during a call has already written its hold.
    """

    def __init__(
        self,
        make_inner: Callable[[Callable[[], None], Callable[[Decimal], None]], AiClient],
        ledger: SpendLedger,
        limits: SpendLimits,
    ) -> None:
        self._ledger = ledger
        self._limits = limits
        self._run_spent = Decimal("0")
        self._dearest = Decimal("0")
        self._held = Decimal("0")
        self._seen_keys: set[str] = set()
        self._cache_misses = 0
        self._inner = make_inner(self._before_attempt, self._count_failed_cost)

    @property
    def cache_misses(self) -> int:
        """The calls that asked for a cache of a part seen before, and got none."""

        return self._cache_misses

    @property
    def run_spent(self) -> Decimal:
        """What this run has counted so far; for the paid tool only."""

        return self._run_spent

    def complete(self, request: AiRequest) -> AiReply:
        """Make one call. Its tries are counted as they start."""

        self._held = Decimal("0")
        reply = self._inner.complete(request)
        cost = reply.usage.cost_usd
        if cost is None:
            raise NoCostReportedError({})
        self._count(cost - self._held)
        self._held = Decimal("0")
        self._dearest = max(self._dearest, cost)
        key = cache_key(request.messages)
        if key is not None:
            if key in self._seen_keys and reply.usage.cached_input_tokens == 0:
                self._cache_misses += 1
            self._seen_keys.add(key)
        return reply

    def _before_attempt(self) -> None:
        which = limit_reached(self._run_spent, self._ledger.total(), self._limits)
        if which is not None:
            raise SpendLimitReachedError({"reason": which})
        self._held = failed_call_cost(self._dearest)
        self._count(self._held)

    def _count_failed_cost(self, cost: Decimal) -> None:
        self._count(cost - self._held)
        self._held = Decimal("0")
        self._dearest = max(self._dearest, cost)

    def _count(self, amount: Decimal) -> None:
        self._run_spent += amount
        self._ledger.add(amount)
