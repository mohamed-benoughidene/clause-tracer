"""The cost so far of a review, from the saved replies (system design 7, Spec 9).

The app shows no estimate before sending (owner, 11 Dec 2026). The cost is the
sum of the prices that came back with the replies.
"""

from decimal import Decimal

from clause_tracer.core.ai import AiRecord
from clause_tracer.core.checks import CostTotal


def total_cost(records: tuple[AiRecord, ...]) -> CostTotal:
    """The cost so far: the sum of known prices, and the count of calls with no price.

    A record is priced only when it holds a reply and that reply's usage holds a
    cost. A failed call counts as unpriced, because its cost is not known. A
    missing price is never estimated (N18, Q-B6).
    """

    known_usd = Decimal("0")
    unpriced_calls = 0
    for record in records:
        reply = record.reply
        if reply is not None and reply.usage.cost_usd is not None:
            known_usd += reply.usage.cost_usd
        else:
            unpriced_calls += 1
    return CostTotal(known_usd=known_usd, unpriced_calls=unpriced_calls)
