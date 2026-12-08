"""Read the number of a reply and find every number in a quote.

The reply gives the value as a string. Code reads it here, with closed
lists only. A text that code cannot read with certainty gives no number
and a reason, so the label becomes unsure (Spec 5, rules 1, 5 and 6).
Nothing here guesses, and nothing here runs on a timer.
"""

import re
from dataclasses import dataclass
from decimal import Decimal

from clause_tracer.core import ReasonCode

DASHES = "-‐‑‒–—−"

_ONES = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}
_TENS = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}
_FRACTION_WORDS = {
    "one-half": Decimal("0.5"),
    "one half": Decimal("0.5"),
    "half": Decimal("0.5"),
    "one-quarter": Decimal("0.25"),
    "one quarter": Decimal("0.25"),
    "quarter": Decimal("0.25"),
    "three-quarters": Decimal("0.75"),
    "three quarters": Decimal("0.75"),
}
_FRACTION_SIGNS = {
    "½": Decimal("0.5"),
    "¼": Decimal("0.25"),
    "¾": Decimal("0.75"),
    "1/2": Decimal("0.5"),
    "1/4": Decimal("0.25"),
    "3/4": Decimal("0.75"),
}
_NONE_WORDS = ("none", "nil")
_NON_ASCII_DIGIT = re.compile(r"(?![0-9])\d")
_UNLIMITED = re.compile(r"^(unlimited|no limits?|without limit)\b", re.IGNORECASE)
_BOUND_WORDS = re.compile(
    r"\b(not less than|no less than|at least|minimum|not more than|no more than|"
    r"at most|maximum|up to|or less|or more|or fewer|or longer|or shorter|"
    r"more than|less than|over|under|exceeding|approximately|about|around)\b",
    re.IGNORECASE,
)
_LARGE_WORD = re.compile(r"\b(?:hundred|thousand|million|billion)\b", re.IGNORECASE)
_LARGE_AFTER = re.compile(r"[ -](?:hundred|thousand|million|billion)\b", re.IGNORECASE)
_FOOTNOTE_END = re.compile(r"(?:[\s*†‡¹²³⁰-⁹]|\[[0-9]+\])+$")
_DIGIT_WITH_LOOK_ALIKE = re.compile(r"\b(?=\w*[0-9])\w*[OolI]\w*\b")
_NEGATIVE = re.compile(rf"(?:^[{DASHES}]\s?[0-9]|[\s(][{DASHES}][0-9])")
_RANGE_JOIN = re.compile(rf"^\s*(?:to|[{DASHES}])\s*$", re.IGNORECASE)
_OPEN_BRACKET = re.compile(r"^\s*\(\s*$")
_CLOSE_BRACKET = re.compile(r"^\s*\)")

_ONES_PATTERN = "|".join(sorted(_ONES, key=len, reverse=True))
_TENS_PATTERN = "|".join(_TENS)
_WORD_PATTERNS = (
    rf"\b(?:{_TENS_PATTERN})[- ](?:{_ONES_PATTERN})\b",
    "|".join(rf"\b{re.escape(word)}\b" for word in sorted(_FRACTION_WORDS, key=len, reverse=True)),
    rf"\b(?:{_TENS_PATTERN}|{_ONES_PATTERN}|none|nil)\b",
)
_TOKEN = re.compile(
    r"(?P<fraction_sign>½|¼|¾|(?<![0-9/])(?:1/2|1/4|3/4)(?![0-9/]))"
    r"|(?P<comma_decimal>[0-9]+,[0-9]{1,2}(?![0-9]))"
    r"|(?P<thousands>[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?)"
    r"|(?P<dot_thousands>[1-9][0-9]{0,2}\.[0-9]{3}(?![0-9]))"
    r"|(?P<plain>[0-9]+(?:\.[0-9]+)?)"
    rf"|(?P<compound>{_WORD_PATTERNS[0]})"
    rf"|(?P<fraction_word>{_WORD_PATTERNS[1]})"
    rf"|(?P<word>{_WORD_PATTERNS[2]})",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class NumberToken:
    """One number found in a text. readings holds two values only when the
    notation is ambiguous (`1.500` is 1.5 or 1500)."""

    start: int
    end: int
    readings: tuple[Decimal, ...]
    is_word: bool

    @property
    def is_ambiguous(self) -> bool:
        return len(self.readings) > 1


@dataclass(frozen=True, slots=True, kw_only=True)
class ParsedValue:
    """What one reply value gives. The fields are the CheckedValue fields of the
    same names; reasons is empty when the value is readable."""

    number: Decimal | None
    range_high: Decimal | None
    unit_as_written: str | None
    unlimited: bool
    reasons: tuple[ReasonCode, ...]


def _word_value(word: str) -> Decimal:
    lowered = word.casefold().replace("-", " ")
    parts = lowered.split(" ")
    if lowered in _FRACTION_WORDS:
        return _FRACTION_WORDS[lowered]
    if lowered in _NONE_WORDS:
        return Decimal(0)
    if len(parts) == 2 and parts[0] in _TENS:
        return Decimal(_TENS[parts[0]] + _ONES[parts[1]])
    if lowered in _TENS:
        return Decimal(_TENS[lowered])
    return Decimal(_ONES[lowered])


def find_numbers(text: str) -> tuple[NumberToken, ...]:
    """Every number in the text, in order of position. A number that a large
    word follows (`one hundred`, `1 million`) is left out: its value is not
    the number written."""

    tokens: list[NumberToken] = []
    for match in _TOKEN.finditer(text):
        kind = match.lastgroup
        value = match.group(0)
        readings: tuple[Decimal, ...]
        if kind == "comma_decimal":
            readings = (Decimal(value.replace(",", ".")), Decimal(value.replace(",", "")))
        elif kind == "thousands":
            readings = (Decimal(value.replace(",", "")),)
        elif kind == "dot_thousands":
            readings = (Decimal(value), Decimal(value.replace(".", "")))
        elif kind == "plain":
            readings = (Decimal(value),)
        elif kind == "fraction_sign":
            readings = (_FRACTION_SIGNS[value],)
        else:
            readings = (_word_value(value),)
        if _LARGE_AFTER.match(text, match.end()) is not None:
            continue
        is_word = kind in ("compound", "fraction_word", "word")
        tokens.append(
            NumberToken(start=match.start(), end=match.end(), readings=readings, is_word=is_word)
        )
    return tuple(tokens)


def number_is_in_quote(number: Decimal, quote: str) -> bool:
    """True when the quote holds this number exactly (Spec 6.1 step 7).
    A decimal and the same value with more zeros are equal; nothing else is.
    A quote with a digit that is not 0 to 9 (Arabic-Indic, full-width) holds no number.
    A figure inside a word that also holds a look-alike letter (`3O`, `l5`) is not a number."""

    if _NON_ASCII_DIGIT.search(quote) is not None:
        return False
    look_alike_words = [m.span() for m in _DIGIT_WITH_LOOK_ALIKE.finditer(quote)]
    return any(
        number in token.readings
        and not any(start < token.end and token.start < end for start, end in look_alike_words)
        for token in find_numbers(quote)
    )


def _unreadable(*reasons: ReasonCode) -> ParsedValue:
    return ParsedValue(
        number=None,
        range_high=None,
        unit_as_written=None,
        unlimited=False,
        reasons=reasons,
    )


def _merge_figures_with_words(
    text: str, tokens: tuple[NumberToken, ...]
) -> list[NumberToken] | None:
    """Join `thirty (30)` into one token. None when the word and the figure differ."""

    merged: list[NumberToken] = []
    index = 0
    while index < len(tokens):
        current = tokens[index]
        following = tokens[index + 1] if index + 1 < len(tokens) else None
        joined = (
            following is not None
            and current.is_word
            and not following.is_word
            and _OPEN_BRACKET.match(text[current.end : following.start]) is not None
            and _CLOSE_BRACKET.match(text[following.end :]) is not None
        )
        if joined and following is not None:
            if current.readings != following.readings:
                return None
            close = _CLOSE_BRACKET.match(text[following.end :])
            end = following.end + (close.end() if close else 0)
            merged.append(
                NumberToken(start=current.start, end=end, readings=current.readings, is_word=False)
            )
            index += 2
            continue
        merged.append(current)
        index += 1
    return merged


def parse_value_text(raw: str) -> ParsedValue:
    """Read the value of a number position from the reply's text (Rules 1, 5, 6).

    "none" is 0. "unlimited" sets `unlimited`. `15 to 30` and `15-30` give a
    range. The unit is kept as written. Bound words, a large number word
    (`hundred`), an ambiguous notation, a word that disagrees with its figure
    and more than one number give no number and the reason VAGUE_WORDING; a
    text with no number gives NO_VALUE.
    """

    text = _FOOTNOTE_END.sub("", raw.strip())
    if text == "" or _NON_ASCII_DIGIT.search(text) is not None:
        return _unreadable(ReasonCode.NO_VALUE)
    unlimited = _UNLIMITED.match(text)
    if unlimited is not None:
        rest = text[unlimited.end() :].strip(" .,;:") or None
        return ParsedValue(
            number=None, range_high=None, unit_as_written=rest, unlimited=True, reasons=()
        )
    if _DIGIT_WITH_LOOK_ALIKE.search(text) is not None:
        return _unreadable(ReasonCode.NO_VALUE)
    if _LARGE_WORD.search(text) is not None:
        return _unreadable(ReasonCode.VAGUE_WORDING)
    if _BOUND_WORDS.search(text) is not None or _NEGATIVE.search(text) is not None:
        return _unreadable(ReasonCode.VAGUE_WORDING)
    tokens = find_numbers(text)
    if len(tokens) == 0:
        return _unreadable(ReasonCode.NO_VALUE)
    if any(token.is_ambiguous for token in tokens):
        return _unreadable(ReasonCode.VAGUE_WORDING)
    merged = _merge_figures_with_words(text, tokens)
    if merged is None:
        return _unreadable(ReasonCode.VAGUE_WORDING)
    first = merged[0]
    last = merged[-1]
    number = first.readings[0]
    range_high: Decimal | None = None
    if len(merged) == 2:
        joint = text[merged[0].end : merged[1].start]
        if _RANGE_JOIN.match(joint) is None:
            return _unreadable(ReasonCode.VAGUE_WORDING)
        range_high = merged[1].readings[0]
        if range_high < number:
            return _unreadable(ReasonCode.VAGUE_WORDING)
    elif len(merged) > 2:
        return _unreadable(ReasonCode.VAGUE_WORDING)
    unit = text[last.end :].strip(" .,;:()") or None
    return ParsedValue(
        number=number, range_high=range_high, unit_as_written=unit, unlimited=False, reasons=()
    )


_DOT_THOUSANDS = re.compile(r"[1-9][0-9]{0,2}\.[0-9]{3}")
_AMOUNT = re.compile(
    r"^(?:[£$€]\s?|(?:GBP|USD|EUR)\s?)?"
    r"(?P<figure>[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]+(?:\.[0-9]+)?)"
    r"(?:\s?(?:GBP|USD|EUR))?$",
    re.IGNORECASE,
)


def parse_amount_text(raw: str) -> Decimal | None:
    """Read a money amount such as `£1,500`, `$500` or `500 GBP`. None when the
    text is anything else; code never guesses a currency or a rate."""

    match = _AMOUNT.match(raw.strip())
    if match is None:
        return None
    figure = match.group("figure")
    if _DOT_THOUSANDS.fullmatch(figure) is not None:
        return None
    return Decimal(figure.replace(",", ""))
