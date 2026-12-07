"""Match, extract, quote-check, label, judge, explain and summarise clauses against a playbook.

Implements Spec section 6.1 steps 6a-11; 6.2; 5.
"""

from clause_tracer.checking.number_text import (
    NumberToken,
    ParsedValue,
    find_numbers,
    number_is_in_quote,
    parse_amount_text,
    parse_value_text,
)
from clause_tracer.checking.quote_check import (
    QuoteFailure,
    QuoteFound,
    QuoteRefused,
    check_quote,
)

__all__ = [
    "NumberToken",
    "ParsedValue",
    "QuoteFailure",
    "QuoteFound",
    "QuoteRefused",
    "check_quote",
    "find_numbers",
    "number_is_in_quote",
    "parse_amount_text",
    "parse_value_text",
]
