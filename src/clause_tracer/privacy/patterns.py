"""The pattern finders: email, phone, ID and bank values (S4-M2-T2).

Each match covers the value only, never its keyword (question 5, the
owner's decision of 21 Nov 2026). A finder never removes an overlap: that
is the job of `resolve_overlaps` (S4-M3-T4).

The finders run twice: on the text as it is, and on a view where each run of
white space, a line break too, is one space. A PDF line break or a
non-breaking space so hides no number, and the first run keeps every value
that the text shows as it is.
"""

import re
from collections.abc import Callable
from typing import Final

from clause_tracer.core import PiiSource, PiiSuggestion, PlaceholderKind, Span
from clause_tracer.privacy._patterns import (
    ACCOUNT_NUMBER_RE,
    CARD_CUE_RE,
    CARD_CUE_WINDOW,
    CARD_FIRST_DIGITS,
    CARD_RE,
    COMPANY_PREFIX_RE,
    EMAIL_RE,
    GAP_RE,
    GB_VAT_RE,
    GB_VAT_WEIGHTS,
    IBAN_RE,
    ID_KEYWORD_RE,
    NEXT_ITEM_RE,
    NINO_RE,
    PHONE_RE,
    SORT_CODE_RE,
)
from clause_tracer.privacy._spans import unique_sorted

_PATTERNS: Final[tuple[tuple[re.Pattern[str], PlaceholderKind], ...]] = (
    (EMAIL_RE, PlaceholderKind.EMAIL),
    (PHONE_RE, PlaceholderKind.PHONE),
    (ID_KEYWORD_RE, PlaceholderKind.ID),
    (SORT_CODE_RE, PlaceholderKind.BANK),
    (ACCOUNT_NUMBER_RE, PlaceholderKind.BANK),
    (NINO_RE, PlaceholderKind.ID),
    (COMPANY_PREFIX_RE, PlaceholderKind.ID),
)


def _suggestion(start: int, end: int, kind: PlaceholderKind) -> PiiSuggestion:
    return PiiSuggestion(span=Span(start=start, end=end), kind=kind, source=PiiSource.PATTERN)


def iban_is_valid(candidate: str) -> bool:
    """Say whether an IBAN passes the mod-97 check.

    Input:   one candidate IBAN, with or without spaces.
    Output:  true only for 15 to 34 ASCII letters and digits that pass it.
    Raises:  nothing.
    Effects: none (T1).
    """

    compact = candidate.replace(" ", "")
    has_iban_length = 15 <= len(compact) <= 34
    has_iban_characters = compact.isascii() and compact.isalnum()
    starts_with_a_country = compact[:2].isalpha()
    if not (has_iban_length and has_iban_characters and starts_with_a_country):
        return False
    rearranged = compact[4:] + compact[:4]
    digits = "".join(str(int(character, 36)) for character in rearranged)
    return int(digits) % 97 == 1


def luhn_is_valid(digits: str) -> bool:
    """Say whether a string of digits passes the Luhn check."""

    if not digits or not digits.isdecimal():
        return False
    total = 0
    for index, character in enumerate(reversed(digits)):
        value = int(character)
        if index % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def gb_vat_is_valid(candidate: str) -> bool:
    """Say whether a candidate GB VAT number passes its checksum."""

    digits = "".join(character for character in candidate if character.isdecimal())
    if len(digits) not in (9, 12):
        return False
    weighted = zip(GB_VAT_WEIGHTS, digits[:9], strict=True)
    remainder = sum(weight * int(digit) for weight, digit in weighted) % 97
    has_high_start = int(digits[:3]) >= 100
    return remainder == 0 or (has_high_start and remainder in (42, 55))


def has_card_cue(text: str, start: int) -> bool:
    """Say whether a card cue word lies in the 40 characters before `start`."""

    return CARD_CUE_RE.search(text, max(0, start - CARD_CUE_WINDOW), start) is not None


def card_is_valid(text: str, match: re.Match[str]) -> bool:
    """Say whether a card candidate passes the length, Luhn and gate rules."""

    digits = "".join(character for character in match.group() if character.isdecimal())
    has_card_length = 13 <= len(digits) <= 19
    has_issuer_digit = digits[0] in CARD_FIRST_DIGITS
    return (
        has_card_length
        and luhn_is_valid(digits)
        and (has_issuer_digit or has_card_cue(text, match.start()))
    )


_CHECKED: Final[
    tuple[tuple[re.Pattern[str], PlaceholderKind, Callable[[str, re.Match[str]], bool]], ...]
] = (
    (IBAN_RE, PlaceholderKind.BANK, lambda text, match: iban_is_valid(match.group())),
    (GB_VAT_RE, PlaceholderKind.ID, lambda text, match: gb_vat_is_valid(match.group())),
    (CARD_RE, PlaceholderKind.BANK, card_is_valid),
)


def _spaced_view(text: str) -> tuple[str, tuple[int, ...]]:
    """Make each run of white space one space, with the index of each character.

    A line break before a clause number or a list mark stays a line break, so
    no value runs into it.
    """

    pieces: list[str] = []
    indexes: list[int] = []
    written = 0
    for gap in GAP_RE.finditer(text):
        pieces.append(text[written : gap.start()])
        indexes.extend(range(written, gap.start()))
        starts_an_item = "\n" in gap.group() and NEXT_ITEM_RE.match(text, gap.end()) is not None
        pieces.append("\n" if starts_an_item else " ")
        indexes.append(gap.start())
        written = gap.end()
    pieces.append(text[written:])
    indexes.extend(range(written, len(text)))
    return "".join(pieces), tuple(indexes)


def _shaped_values(text: str) -> list[PiiSuggestion]:
    """Every value found by its shape or its keyword."""

    suggestions: list[PiiSuggestion] = []
    for pattern, kind in _PATTERNS:
        for match in pattern.finditer(text):
            start, end = match.span("v") if "v" in pattern.groupindex else match.span()
            suggestions.append(_suggestion(start, end, kind))
    return suggestions


def _checked_values(text: str) -> list[PiiSuggestion]:
    """Every value that also passes its own check."""

    suggestions: list[PiiSuggestion] = []
    for pattern, kind, is_valid in _CHECKED:
        for match in pattern.finditer(text):
            if is_valid(text, match):
                suggestions.append(_suggestion(match.start(), match.end(), kind))
    return suggestions


def _is_part_of(inner: PiiSuggestion, outer: PiiSuggestion) -> bool:
    """Say whether `outer` is a longer hit of the same kind around `inner`."""

    is_around = outer.span.start <= inner.span.start and inner.span.end <= outer.span.end
    return inner.kind == outer.kind and inner.span != outer.span and is_around


def find_patterns(text: str) -> tuple[PiiSuggestion, ...]:
    """Find emails, phones and keyword-gated ID and bank values.

    Input:   the contract text.
    Output:  one suggestion for each value, sorted, with no duplicate. A value
             may hold a line break or other white space.
    Raises:  nothing.
    Effects: none (T1).
    """

    view, indexes = _spaced_view(text)
    as_written = [*_shaped_values(text), *_checked_values(text)]
    shaped = _shaped_values(view)
    across_gaps: list[PiiSuggestion] = []
    from_view: list[PiiSuggestion] = []
    for number, hit in enumerate((*shaped, *_checked_values(view))):
        start = indexes[hit.span.start]
        end = indexes[hit.span.end - 1] + 1
        moved = _suggestion(start, end, hit.kind)
        crosses_a_gap = text[start:end] != view[hit.span.start : hit.span.end]
        if crosses_a_gap:
            across_gaps.append(moved)
        elif number < len(shaped):
            # A checked value with no gap in it was judged above: the view
            # must not bring a card cue closer to it.
            from_view.append(moved)
    kept = [
        item
        for item in (*as_written, *from_view)
        if not any(_is_part_of(item, longer) for longer in across_gaps)
    ]
    return unique_sorted((*kept, *across_gaps))
