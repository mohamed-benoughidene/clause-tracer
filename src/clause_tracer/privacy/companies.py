"""Company names by suffix, with the words that lead them cut off (S4-M2-T5)."""

import re
from typing import Final

from clause_tracer.core import PiiSource, PiiSuggestion, PlaceholderKind, Span
from clause_tracer.privacy._patterns import COMPANY_RE
from clause_tracer.privacy._spans import unique_sorted

COMPANY_LEAD_WORDS: Final[tuple[str, ...]] = (
    "The",
    "This",
    "Each",
    "Any",
    "Such",
    "Our",
    "Your",
    "Its",
    "Their",
    "If",
    "Where",
    "Unless",
    "Pay",
    "Payment",
    "Notice",
    "Notices",
    "Invoice",
    "Deliver",
    "Send",
    "Contact",
    "Between",
    "Agreement",
    "Services",
    "Client",
    "Customer",
    "Please",
    "Notify",
    "Attention",
)
COMPANY_ROLE_WORDS: Final[frozenset[str]] = frozenset(
    {
        "agency",
        "developer",
        "client",
        "customer",
        "supplier",
        "contractor",
        "consultant",
        "company",
        "employer",
        "employee",
        "licensor",
        "licensee",
        "buyer",
        "seller",
        "landlord",
        "tenant",
        "party",
        "parties",
    }
)
_CONNECTORS: Final[frozenset[str]] = frozenset({"and", "&", "of"})


# In a name written all in capitals, these cut like the lead words above.
CAPITAL_LEAD_WORDS: Final[frozenset[str]] = frozenset(
    word.casefold() for word in COMPANY_LEAD_WORDS
) | frozenset({"and", "among", "between", "by", "of"})
# `LIMITED` or `INCORPORATED` in capitals after one of these is not an ending.
NOT_BEFORE_A_CAPITAL_ENDING: Final[frozenset[str]] = frozenset(
    {
        "a",
        "an",
        "and",
        "any",
        "are",
        "as",
        "be",
        "being",
        "expressly",
        "further",
        "is",
        "not",
        "or",
        "shall",
        "solely",
        "strictly",
        "the",
        "this",
        "to",
        "was",
        "were",
    }
)


def _is_lead(word: str) -> bool:
    is_listed = word in COMPANY_LEAD_WORDS or word in _CONNECTORS
    is_listed_in_capitals = word.isupper() and word.casefold() in CAPITAL_LEAD_WORDS
    return is_listed or is_listed_in_capitals


def _name_start(words: list[str]) -> int | None:
    """The index of the first word of the name, or `None` when no name is left."""

    first = 0
    for index in range(1, len(words) - 1):
        is_and_after_a_role = (
            words[index] in ("and", "AND") and words[index - 1].casefold() in COMPANY_ROLE_WORDS
        )
        if is_and_after_a_role:
            first = index + 1
    while first < len(words) - 1 and _is_lead(words[first]):
        first += 1
    has_no_name_left = len(words) - first < 2
    if has_no_name_left or _is_lead(words[first]) or words[first].startswith("("):
        return None
    is_a_capital_ending = words[-1] in ("LIMITED", "INCORPORATED")
    if is_a_capital_ending and words[-2].rstrip(",").casefold() in NOT_BEFORE_A_CAPITAL_ENDING:
        return None
    return first


def find_companies(text: str) -> tuple[PiiSuggestion, ...]:
    """Find company names by their suffix.

    Input:   the contract text.
    Output:  one suggestion for each company, sorted, with no duplicate.
    Raises:  nothing.
    Effects: none (T1).
    """

    suggestions: list[PiiSuggestion] = []
    for match in COMPANY_RE.finditer(text):
        start, end = match.span()
        words = [
            (start + word.start(), word.group()) for word in re.finditer(r"\S+", text[start:end])
        ]
        candidates = [words]
        # A name can follow another table cell: also read the last cell alone.
        last_cell = text.rfind("\t", start, end) + 1
        if last_cell:
            candidates.append([word for word in words if word[0] >= last_cell])
        for candidate in candidates:
            first = _name_start([word for _, word in candidate])
            if first is None:
                continue
            suggestions.append(
                PiiSuggestion(
                    span=Span(start=candidate[first][0], end=end),
                    kind=PlaceholderKind.COMPANY,
                    source=PiiSource.RULE,
                )
            )
    return unique_sorted(suggestions)
