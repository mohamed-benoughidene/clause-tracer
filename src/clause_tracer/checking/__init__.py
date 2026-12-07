"""Match, extract, quote-check, label, judge, explain and summarise clauses against a playbook.

Implements Spec section 6.1 steps 6a-11; 6.2; 5.
"""

from clause_tracer.checking.quote_check import (
    QuoteFailure,
    QuoteFound,
    QuoteRefused,
    check_quote,
)

__all__ = [
    "QuoteFailure",
    "QuoteFound",
    "QuoteRefused",
    "check_quote",
]
