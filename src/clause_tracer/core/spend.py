"""The rules of the spend guard (S9-M6-T1): pure, with no file and no clock.

The app shows no money figure (owner, 11 and 12 Dec 2026). These rules count the
recorded cost of calls so that a paid run stops at a limit. The limit of one run
comes from the person who starts the run; the limit of all runs is the owner's
budget of 11 Dec 2026, which stage 9 and stage 10 share.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from clause_tracer.core.ai import PromptMessage

TOTAL_LIMIT_USD = Decimal("4.75")
"""The owner's budget for real calls, for stage 9 and stage 10 together (11 Dec 2026)."""

FAILED_CALL_FLOOR_USD = Decimal("0.01")
"""What a failed call counts at least. OpenRouter may charge for it (owner, 12 Dec 2026)."""

LimitName = Literal["run", "total"]


@dataclass(frozen=True, slots=True, kw_only=True)
class SpendLimits:
    """The two limits of a paid run, in US dollars."""

    run_usd: Decimal
    total_usd: Decimal

    def __post_init__(self) -> None:
        if self.run_usd <= 0 or self.total_usd <= 0:
            raise ValueError("a spend limit is more than zero")


def failed_call_cost(dearest_so_far: Decimal) -> Decimal:
    """What a call with no reply counts: the dearest reply of the run, and 1 cent at least."""

    return max(dearest_so_far, FAILED_CALL_FLOOR_USD)


def limit_reached(
    run_spent: Decimal, total_spent: Decimal, limits: SpendLimits
) -> LimitName | None:
    """The limit that stops the next call, or None. The check is made before a call, so
    one call can pass a limit by at most its own cost."""

    if total_spent >= limits.total_usd:
        return "total"
    if run_spent >= limits.run_usd:
        return "run"
    return None


def cache_key(messages: Sequence[PromptMessage]) -> str | None:
    """The text a call asks the AI service to cache, or None when it asks for none.

    A call asks for a cache when two messages of one role follow each other: the
    adapter marks every such part but the last. The key is the first marked part.
    """

    for first, second in zip(messages, messages[1:], strict=False):
        if first.role == second.role:
            return first.text
    return None
