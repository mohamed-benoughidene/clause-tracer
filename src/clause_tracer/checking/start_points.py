"""The start point of a payment term (Spec 5, rule 5; system design 15.8).

Payment days count from the invoice date. A start point that is another
event makes the value unsure. The receipt, emailing, sending or issue of
an invoice counts as the invoice date when the word "invoice" stands in
the start point or in the cited text (S1, 2 Jan 2027). The wordings of
the invoice date are a closed list, and the whole text must be one of
them after a few leading filler words; everything else is OTHER.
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
# Emailing, sending and issue of an invoice (S1). Whole words, so that "consent"
# does not read as "sent".
_ISSUE_WORDS = re.compile(r"\b(?:e-?mailed|e-?mailing|sent|sending|issue|issued|issuing)\b")
_INVOICE_WORD = re.compile(r"\binvoices?\b")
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
    "deliverable",
    "work",
    "services",
    "funds",
)
_LEADING_FILLER = frozenset({"from", "after", "following", "of", "on", "the"})
# Words that a start point may hold when the cited text names the invoice (S10B-M1-T4,
# owner item 5): the receipt and issue words, and these closed filler words.
_LISTED_WORDS = frozenset(
    {
        "receipt", "received", "receiving", "emailed", "e-mailed", "emailing", "e-mailing",
        "sent", "sending", "issue", "issued", "issuing", "date", "day", "days", "after",
        "following", "from", "of", "on", "upon", "its", "it", "is", "was", "the", "thereof",
        "such", "same", "when", "being", "has", "been",
    }
)  # fmt: skip
_SPACE_RUN = re.compile(r"\s+")


def classify_start_point(start_point_as_written: str | None) -> StartPoint:
    """Say what the start point is. The text is folded to lower case with one
    space between words. Any other event word wins. The invoice date is the
    answer when the whole text, after leading filler words (`from`, `the`), is
    one of the listed wordings. Then a receipt, emailing, sending or issue word
    gives RECEIPT_OF_INVOICE. Everything else is OTHER."""

    if start_point_as_written is None or start_point_as_written.strip() == "":
        return StartPoint.NOT_GIVEN
    folded = _SPACE_RUN.sub(" ", start_point_as_written.casefold()).strip(" .,;:")
    if any(word in folded for word in _OTHER_EVENT_WORDS):
        return StartPoint.OTHER
    words = folded.split(" ")
    while len(words) > 1 and words[0] in _LEADING_FILLER:
        words = words[1:]
    if " ".join(words) in _INVOICE_DATE_PHRASES:
        return StartPoint.INVOICE_DATE
    if any(word in folded for word in _RECEIPT_WORDS) or _ISSUE_WORDS.search(folded):
        return StartPoint.RECEIPT_OF_INVOICE
    return StartPoint.OTHER


def _only_listed_words(start_point_as_written: str | None) -> bool:
    """True when every word of the start point, before a trailing "by ..." part, is listed."""

    if start_point_as_written is None:
        return False
    folded = _SPACE_RUN.sub(" ", start_point_as_written.casefold()).strip(" .,;:")
    before_by = folded.split(" by ", 1)[0]
    words = [word.strip(".,;:") for word in before_by.split(" ") if word.strip(".,;:")]
    return bool(words) and all(word in _LISTED_WORDS for word in words)


def _names_invoice(text: str | None) -> bool:
    """True when the text holds the whole word "invoice", singular or plural."""

    return text is not None and _INVOICE_WORD.search(text.casefold()) is not None


def start_point_reasons(
    start_point_as_written: str | None, *, cited_text: str
) -> tuple[ReasonCode, ...]:
    """OTHER_START_POINT for a start point that is not the invoice date, else nothing.

    A receipt, emailing, sending or issue counts as the invoice date only when
    the word "invoice" stands in the start point, or in `cited_text` (the sent
    text of the cited sentences) and the start point holds only listed words
    (S1, owner item 5). A start point that is not given adds no reason (Spec 5,
    rule 5)."""

    kind = classify_start_point(start_point_as_written)
    cited_may_help = _names_invoice(cited_text) and _only_listed_words(start_point_as_written)
    names_invoice = _names_invoice(start_point_as_written) or cited_may_help
    if kind is StartPoint.OTHER or (kind is StartPoint.RECEIPT_OF_INVOICE and not names_invoice):
        return (ReasonCode.OTHER_START_POINT,)
    return ()
