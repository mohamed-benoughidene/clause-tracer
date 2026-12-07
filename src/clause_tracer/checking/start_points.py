"""The start point of a payment term (Spec 5, rule 5; system design 15.8).

Payment days count from the invoice date. A start point that is another
event, or the receipt of the invoice, makes the value unsure. The
wordings of the invoice date are a closed list, and the whole text must
be one of them after a few leading filler words; everything else is
OTHER.
"""

import re
from enum import StrEnum

from clause_tracer.core import ReasonCode


class StartPoint(StrEnum):
    """What a start point, as written, is."""

    NOT_GIVEN = "not_given"
    INVOICE_DATE = "invoice_date"
    RECEIPT_OF_INVOICE = "receipt_of_invoice"
    OTHER = "other"


_INVOICE_DATE_PHRASES = (
    "invoice date",
    "date of invoice",
    "date of the invoice",
    "date on the invoice",
    "invoice issue date",
    "date the invoice is issued",
    "date of issue of the invoice",
)
_RECEIPT_WORDS = ("receipt", "received", "receiving", "date of receipt")
_OTHER_EVENT_WORDS = (
    "acceptance",
    "accepted",
    "approval",
    "approved",
    "delivery",
    "delivered",
    "completion",
    "completed",
    "signature",
    "signing",
    "end of",
    "statement",
)
_LEADING_FILLER = frozenset({"from", "after", "following", "of", "on", "the"})
_SPACE_RUN = re.compile(r"\s+")


def classify_start_point(start_point_as_written: str | None) -> StartPoint:
    """Say what the start point is. The text is folded to lower case with one
    space between words. Any other event word wins, then a receipt word. The
    invoice date is the answer only when the whole text, after leading filler
    words (`from`, `the`), is one of the listed wordings; everything else,
    including a listed wording with more words around it, is OTHER."""

    if start_point_as_written is None or start_point_as_written.strip() == "":
        return StartPoint.NOT_GIVEN
    folded = _SPACE_RUN.sub(" ", start_point_as_written.casefold()).strip(" .,;:")
    if any(word in folded for word in _OTHER_EVENT_WORDS):
        return StartPoint.OTHER
    if any(word in folded for word in _RECEIPT_WORDS):
        return StartPoint.RECEIPT_OF_INVOICE
    words = folded.split(" ")
    while len(words) > 1 and words[0] in _LEADING_FILLER:
        words = words[1:]
    if " ".join(words) in _INVOICE_DATE_PHRASES:
        return StartPoint.INVOICE_DATE
    return StartPoint.OTHER


def start_point_reasons(start_point_as_written: str | None) -> tuple[ReasonCode, ...]:
    """OTHER_START_POINT for a start point that is not the invoice date, else nothing.
    A start point that is not given adds no reason (Spec 5, rule 5)."""

    kind = classify_start_point(start_point_as_written)
    if kind in (StartPoint.OTHER, StartPoint.RECEIPT_OF_INVOICE):
        return (ReasonCode.OTHER_START_POINT,)
    return ()
