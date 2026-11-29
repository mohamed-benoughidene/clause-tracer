"""The hidden findings of one document, and their boxes, under one limit (S5-M6-T9).

A finding with `n` boxes is `1 + n` items: one for the finding and one for
each place it is shown. The limit covers the findings of every reader of
one document. A document over it is refused; its findings are never cut.
"""

from collections.abc import Iterable

from clause_tracer.core import HiddenText, InputTooLargeError
from clause_tracer.ingest.limits import MAX_HIDDEN_ITEMS


def item_count(findings: Iterable[HiddenText]) -> int:
    """Return the items of the findings: one for each finding and each box."""
    return sum(1 + len(finding.boxes) for finding in findings)


def check_items(items: int) -> None:
    """Refuse a document over the limit, with the count and the limit."""
    if items > MAX_HIDDEN_ITEMS:
        raise InputTooLargeError({"hidden_items": items, "limit_hidden_items": MAX_HIDDEN_ITEMS})
