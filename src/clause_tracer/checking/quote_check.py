"""The quote check (Spec 6.1 step 7, system design 15.8).

Finds the quote the AI returned inside the cited sentences of the text
that was sent. The quote must appear exactly once. The fold is the one
of `core`, shared with the last check before drawing, which keeps its
own search (system design 4.2). A quote that fails is retried once by
the caller (Spec 6.2, rule 3); this function only says what failed.
"""

from dataclasses import dataclass
from enum import StrEnum

from clause_tracer.core import Span, fold_for_quote_check


class QuoteFailure(StrEnum):
    """Why a quote was refused. The caller names it when it asks again."""

    EMPTY_QUOTE = "empty_quote"
    NOT_FOUND = "not_found"
    NOT_UNIQUE = "not_unique"


@dataclass(frozen=True, slots=True, kw_only=True)
class QuoteFound:
    """The quote stands once in the region; span points into the text that was sent."""

    span: Span


@dataclass(frozen=True, slots=True, kw_only=True)
class QuoteRefused:
    """The quote was not confirmed; nothing else is known about it."""

    failure: QuoteFailure


def check_quote(text: str, region: Span, quote: str) -> QuoteFound | QuoteRefused:
    """Find `quote` once inside `text[region.start:region.end]`.

    Raises ValueError("region outside text") when the region does not lie
    inside the text. A quote that is empty after folding is refused as
    EMPTY_QUOTE, one that stands nowhere as NOT_FOUND and one that stands more
    than once (counting overlaps) as NOT_UNIQUE.
    """

    region_is_outside_text = region.start < 0 or region.start > region.end or region.end > len(text)
    if region_is_outside_text:
        raise ValueError("region outside text")
    folded_quote = fold_for_quote_check(quote).text.strip(" ")
    if folded_quote == "":
        return QuoteRefused(failure=QuoteFailure.EMPTY_QUOTE)
    folded_region = fold_for_quote_check(text[region.start : region.end])
    quote_length = len(folded_quote)
    places = [
        index
        for index in range(len(folded_region.text) - quote_length + 1)
        if folded_region.text[index : index + quote_length] == folded_quote
    ]
    if len(places) == 0:
        return QuoteRefused(failure=QuoteFailure.NOT_FOUND)
    if len(places) > 1:
        return QuoteRefused(failure=QuoteFailure.NOT_UNIQUE)
    place = places[0]
    start = region.start + folded_region.to_original[place]
    end = region.start + folded_region.to_original[place + quote_length - 1] + 1
    return QuoteFound(span=Span(start=start, end=end))
