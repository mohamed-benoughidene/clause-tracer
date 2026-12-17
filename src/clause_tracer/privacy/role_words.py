"""The role words that the privacy step never hides (S10-M8-T11).

A role word names a side of the contract ("customer", "provider"), not a
person or a company. The find step releases it, unless it is part of a
party name on the party card. The text typed by the user is never released:
its source is `USER`, so the user's choice wins (Spec 4.2).
"""

from collections.abc import Sequence
from typing import Final

from clause_tracer.core import PiiSource, PiiSuggestion, Span
from clause_tracer.privacy.resolve import normalised_text

ROLE_WORDS: Final[frozenset[str]] = frozenset(
    {
        "customer",
        "client",
        "provider",
        "service provider",
        "contractor",
        "independent contractor",
        "consultant",
        "freelancer",
        "supplier",
        "vendor",
        "designer",
        "developer",
        "artist",
        "owner",
        "company",
        "party",
        "parties",
        "disclosing party",
        "receiving party",
    }
)


def _overlaps(first: Span, second: Span) -> bool:
    """Say whether two spans share at least one character."""

    return first.start < second.end and second.start < first.end


def release_role_words(
    suggestions: Sequence[PiiSuggestion],
    text: str,
    party_spans: Sequence[Span],
    side_words: frozenset[str],
    party_words: frozenset[str] = frozenset(),
) -> tuple[PiiSuggestion, ...]:
    """Drop each suggestion that is only a role word or a side word.

    Input:   the suggestions, the contract text, the spans of the party card,
             the words of the playbook's side and the folded words of the
             party names on the card.
    Output:  the kept suggestions, in input order. A suggestion is released
             only when its source is neither `PARTY_DETAILS` nor `USER`, its
             folded text is one role word or one side word, it is not a word
             of a party name on the card, and its span overlaps no party span.
    Raises:  nothing.
    Effects: none (T1).
    """

    kept: list[PiiSuggestion] = []
    for suggestion in suggestions:
        is_party_or_user = suggestion.source in (PiiSource.PARTY_DETAILS, PiiSource.USER)
        span_text = text[suggestion.span.start : suggestion.span.end]
        folded = normalised_text(span_text)
        is_role_word = folded in ROLE_WORDS or folded in side_words
        is_on_the_party_card = folded in party_words or any(
            _overlaps(suggestion.span, party_span) for party_span in party_spans
        )
        if not is_party_or_user and is_role_word and not is_on_the_party_card:
            continue
        kept.append(suggestion)
    return tuple(kept)
