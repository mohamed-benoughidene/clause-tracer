"""Hidden characters in the text of every reader, pure code (S5-M5-T4).

Three checks run on the text alone: a tag character (a message written in
tags), a bidi control (a reversal of the shown order), and a zero-width
character. The zero-width tier always flags the byte-order mark, the
zero-width space, the joiners and the word joiner, and every other code
point that the wide fold drops and no other check flags. The judgement tier
flags the other invisible marks only inside a word, so `Müller`,
`Ångström` and a flag emoji stay unflagged, and one shape selector after a
CJK ideograph stays unflagged. A soft hyphen is never
flagged: it is part of a word.
"""

import unicodedata
from collections.abc import Callable, Sequence
from typing import Final

from clause_tracer.core import Glyph, HiddenReason, HiddenText, PageBox, Span
from clause_tracer.ingest._hidden_items import check_items

_TAG_FIRST: Final[int] = 0xE0000
_TAG_LAST: Final[int] = 0xE007F
_TAG_TERMINATOR: Final[str] = "\U000e007f"
_FLAG_BASE: Final[str] = "\U0001f3f4"
_BOM: Final[str] = "\ufeff"


def _tag_sequence(letters: str) -> str:
    """The tag characters of one string, then the tag terminator."""
    return "".join(chr(_TAG_FIRST + ord(letter)) for letter in letters) + _TAG_TERMINATOR


_FLAG_SEQUENCES: Final[frozenset[str]] = frozenset(
    _tag_sequence(letters) for letters in ("gbeng", "gbsct", "gbwls")
)

_BIDI_CONTROLS: Final[frozenset[str]] = frozenset(
    chr(code) for code in (*range(0x202A, 0x202F), *range(0x2066, 0x206A))
)

# The rest of the code points that the wide fold drops and no other check
# flags: always `ZERO_WIDTH`.
_DROPPED_ELSEWHERE_RANGES: Final[tuple[tuple[int, int], ...]] = (
    (0xFFF0, 0xFFF8),  # unassigned code points kept for annotation characters
    (0x1BCA0, 0x1BCA3),  # shorthand format controls
    (0x1D173, 0x1D17A),  # musical symbol format controls
    (0xE0080, 0xE00FF),  # tags that no language uses
    (0xE01F0, 0xE0FFF),  # the rest of the tags block
)

_ZERO_WIDTH_ALWAYS: Final[frozenset[str]] = frozenset(
    "\u200b\u200c\u200d\u2060\u2065\ufeff"
) | frozenset(
    chr(code) for first, last in _DROPPED_ELSEWHERE_RANGES for code in range(first, last + 1)
)

_SHAPE_SELECTOR_RANGES: Final[tuple[tuple[int, int], ...]] = (
    (0xFE00, 0xFE0F),
    (0xE0100, 0xE01EF),
)
_IDEOGRAPH_PREFIXES: Final[tuple[str, ...]] = (
    "CJK UNIFIED IDEOGRAPH",
    "CJK COMPATIBILITY IDEOGRAPH",
)

JUDGEMENT_MARKS: Final[frozenset[str]] = frozenset(
    chr(code)
    for code in (
        0x034F,
        0x061C,
        0x115F,
        0x1160,
        0x17B4,
        0x17B5,
        *range(0x180B, 0x1810),
        0x200E,
        0x200F,
        *range(0x2061, 0x2065),
        *range(0x206A, 0x2070),
        0x3164,
        *range(0xFE00, 0xFE10),
        0xFFA0,
        *range(0xE0100, 0xE01F0),
    )
)

_REASON_ORDER: Final[dict[HiddenReason, int]] = {
    reason: index for index, reason in enumerate(HiddenReason)
}


def _is_tag(character: str) -> bool:
    return _TAG_FIRST <= ord(character) <= _TAG_LAST


def _runs(text: str, belongs: Callable[[str], bool]) -> tuple[tuple[int, int], ...]:
    """Return the maximal runs of characters that belong, as half-open offsets."""
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for index, character in enumerate(text):
        if belongs(character):
            if start is None:
                start = index
        elif start is not None:
            runs.append((start, index))
            start = None
    if start is not None:
        runs.append((start, len(text)))
    return tuple(runs)


def _is_flag_sequence(text: str, start: int, end: int) -> bool:
    """True when the tag run is the subdivision of the flag before it.

    Only the flags of England, Scotland and Wales are exempt. Any other tag
    run after a black flag is a message, and is flagged whole.
    """
    return start > 0 and text[start - 1] == _FLAG_BASE and text[start:end] in _FLAG_SEQUENCES


def _is_shape_selector(character: str) -> bool:
    """True for a variation selector that chooses the shape of a glyph."""
    code = ord(character)
    return any(first <= code <= last for first, last in _SHAPE_SELECTOR_RANGES)


def _after_an_ideograph(text: str, start: int, end: int) -> bool:
    """True when the run is one shape selector after a CJK ideograph."""
    if end - start != 1 or start == 0 or not _is_shape_selector(text[start]):
        return False
    return unicodedata.name(text[start - 1], "").startswith(_IDEOGRAPH_PREFIXES)


def _inside_a_word(text: str, start: int, end: int) -> bool:
    """True when a letter stands before the run and after it.

    A run at the start or the end of the text, after an emoji, a space or a
    digit, or before punctuation is not inside a word.
    """
    if start == 0 or end >= len(text):
        return False
    return text[start - 1].isalpha() and text[end].isalpha()


def _spans(indices: set[int]) -> tuple[Span, ...]:
    """Merge the indices that touch into spans."""
    spans: list[Span] = []
    for index in sorted(indices):
        if spans and index == spans[-1].end:
            spans[-1] = Span(start=spans[-1].start, end=index + 1)
        else:
            spans.append(Span(start=index, end=index + 1))
    return tuple(spans)


def _boxes(
    span: Span,
    char_map: Sequence[int | None],
    glyphs: Sequence[Glyph],
) -> tuple[PageBox, ...]:
    """The distinct glyph boxes of the characters of a span, in order."""
    if not char_map or not glyphs:
        return ()
    boxes: list[PageBox] = []
    seen: set[int] = set()
    for index in range(span.start, min(span.end, len(char_map))):
        entry = char_map[index]
        if entry is None or entry in seen or entry >= len(glyphs):
            continue
        seen.add(entry)
        boxes.append(glyphs[entry].box)
    return tuple(boxes)


def _order(finding: HiddenText) -> tuple[int, int]:
    start = finding.span.start if finding.span is not None else 0
    return start, _REASON_ORDER[finding.reason]


def find_invisible(
    text: str,
    char_map: Sequence[int | None] = (),
    glyphs: Sequence[Glyph] = (),
    used_items: int = 0,
) -> tuple[HiddenText, ...]:
    """Return the hidden characters of a text, ordered by start.

    A tag character is any code point from U+E0000 to U+E007F, except the
    tags of the flags of England, Scotland and Wales. A bidi control is one
    finding for each control. A zero-width character is always flagged, except a
    byte-order mark at index 0 and a soft hyphen; the judgement marks are
    flagged only inside a word. Findings of one reason that touch merge.

    When `char_map` and `glyphs` are given, each finding holds the distinct
    glyph boxes of its characters; otherwise `boxes` is empty.

    Raises `InputTooLargeError` when the findings and their boxes pass the
    hidden-item limit, counting the `used_items` of the caller. The scan
    stops at the first finding that passes it.
    """
    flagged: dict[HiddenReason, set[int]] = {
        HiddenReason.TAG_CHARACTER: set(),
        HiddenReason.BIDI_CONTROL: set(),
        HiddenReason.ZERO_WIDTH: set(),
    }
    for start, end in _runs(text, _is_tag):
        if not _is_flag_sequence(text, start, end):
            flagged[HiddenReason.TAG_CHARACTER].update(range(start, end))
    for index, character in enumerate(text):
        if character in _BIDI_CONTROLS:
            flagged[HiddenReason.BIDI_CONTROL].add(index)
        is_first_bom = character == _BOM and index == 0
        if character in _ZERO_WIDTH_ALWAYS and not is_first_bom:
            flagged[HiddenReason.ZERO_WIDTH].add(index)
    for start, end in _runs(text, JUDGEMENT_MARKS.__contains__):
        if _after_an_ideograph(text, start, end):
            continue
        if _inside_a_word(text, start, end):
            flagged[HiddenReason.ZERO_WIDTH].update(range(start, end))

    findings: list[HiddenText] = []
    items = used_items
    for reason, indices in flagged.items():
        for span in _spans(indices):
            finding = HiddenText(span=span, reason=reason, boxes=_boxes(span, char_map, glyphs))
            findings.append(finding)
            items += 1 + len(finding.boxes)
            check_items(items)
    return tuple(sorted(findings, key=_order))
