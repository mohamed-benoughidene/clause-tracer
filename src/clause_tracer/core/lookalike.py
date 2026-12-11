"""The look-alike rule (D23; S8-M8-T3).

A word that mixes Latin letters or digits with a Cyrillic or Greek letter that
looks like a Latin one is flagged, so a word that hides in another alphabet is
not read as what it looks like. The script data and the confusable
prototypes are generated into `_lookalike_data.py`, so `core` reads no file at
run time (Constitution T1).
"""

import unicodedata
from bisect import bisect_right
from dataclasses import dataclass
from typing import Final

from clause_tracer.core._lookalike_data import CONFUSABLES, SCRIPT_RANGES
from clause_tracer.core.wording import Span

_SCRIPT_STARTS: Final[tuple[int, ...]] = tuple(start for start, _, _ in SCRIPT_RANGES)

_LATIN: Final[str] = "Latin"
_MIXING_SCRIPTS: Final[frozenset[str]] = frozenset({"Cyrillic", "Greek"})

# A word is a run of letters, marks, format characters, decimal digits and the
# straight apostrophe. Any other character ends it, the curly apostrophe too.
_APOSTROPHE: Final[str] = "'"
_EXTRA_WORD_CATEGORIES: Final[frozenset[str]] = frozenset({"Cf", "Nd"})


@dataclass(frozen=True, slots=True, kw_only=True)
class LookAlike:
    """One flagged word: where it is, and the confusable characters in it."""

    span: Span
    characters: tuple[str, ...]


def _script(character: str) -> str:
    """The script of one character, from the vendored Scripts.txt ranges."""

    code = ord(character)
    index = bisect_right(_SCRIPT_STARTS, code) - 1
    if index < 0:
        return ""
    start, end, script = SCRIPT_RANGES[index]
    return script if start <= code <= end else ""


def _is_word_character(character: str) -> bool:
    category = unicodedata.category(character)
    return (
        category[0] in {"L", "M"} or category in _EXTRA_WORD_CATEGORIES or character == _APOSTROPHE
    )


def _is_latin_letter(character: str) -> bool:
    return unicodedata.category(character)[0] == "L" and _script(character) == _LATIN


def _counts_as_latin_side(character: str) -> bool:
    """A Latin letter, or any decimal digit (the Latin side of a mixed word)."""

    return _is_latin_letter(character) or unicodedata.category(character) == "Nd"


def _is_latin_prototype(prototype: str) -> bool:
    """Every character is a Latin letter, an ASCII digit or a mark, and one is a letter or digit."""

    has_letter_or_digit = False
    for character in prototype:
        category = unicodedata.category(character)
        if _is_latin_letter(character) or "0" <= character <= "9":
            has_letter_or_digit = True
        elif category[0] != "M":
            return False
    return has_letter_or_digit


def _confusable_characters(word: str) -> tuple[str, ...]:
    """The Cyrillic or Greek letters of the word whose prototype is Latin."""

    if not any(_counts_as_latin_side(character) for character in word):
        return ()
    found: list[str] = []
    for character in word:
        is_mixing_letter = (
            _script(character) in _MIXING_SCRIPTS and unicodedata.category(character)[0] == "L"
        )
        if not is_mixing_letter:
            continue
        prototype = CONFUSABLES.get(character)
        if prototype is not None and _is_latin_prototype(prototype):
            found.append(character)
    return tuple(found)


def find_lookalikes(text: str) -> tuple[LookAlike, ...]:
    """Find the words that mix Latin with Cyrillic or Greek look-alikes.

    Input:   one text.
    Output:  one LookAlike for each flagged word, in text order. Each span is
             the whole word and each characters tuple holds its confusable
             characters. Empty when no word is flagged.
    Effects: none.
    """

    results: list[LookAlike] = []
    start = 0
    while start < len(text):
        if not _is_word_character(text[start]):
            start += 1
            continue
        end = start
        while end < len(text) and _is_word_character(text[end]):
            end += 1
        characters = _confusable_characters(text[start:end])
        if characters:
            results.append(LookAlike(span=Span(start=start, end=end), characters=characters))
        start = end
    return tuple(results)


def plain_letters(text: str) -> str:
    """Write the look-alike letters of a mixed word as the Latin letters they match.

    Input:   one text.
    Output:  the text with each flagged letter replaced by one Latin letter, so
             every offset stays the same. A letter with no one-letter Latin
             prototype stays.
    Effects: none.
    """

    characters = list(text)
    for found in find_lookalikes(text):
        for index in range(found.span.start, found.span.end):
            character = text[index]
            if character not in found.characters:
                continue
            prototype = CONFUSABLES[character]
            is_one_latin_letter = (
                len(prototype) == 1 and prototype.isascii() and prototype.isalpha()
            )
            if not is_one_latin_letter:
                continue
            # The finders read capitals, so a capital stays one; "l" there is "I".
            if character.isupper():
                prototype = "I" if prototype == "l" else prototype.upper()
            characters[index] = prototype
    return "".join(characters)
