"""Windows over a long text, and the merge of what each window finds (ADR 0008)."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

WINDOW_CHARS: Final[int] = 20_000
OVERLAP_CHARS: Final[int] = 1_000


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """A half-open range of the text, counted in code points."""

    start: int
    end: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Hit:
    """One entity that the engine found, as a half-open range with its Presidio name."""

    start: int
    end: int
    entity: str


def _after_blank_line(text: str, index: int) -> bool:
    """True when `text[:index]` ends with a blank line (a line break after a line break)."""

    if text[index - 1] != "\n":
        return False
    before = index - 1
    while before > 0 and text[before - 1] == "\r":
        before -= 1
    return before > 0 and text[before - 1] == "\n"


def _after_line_break(text: str, index: int) -> bool:
    return text[index - 1] == "\n"


def _after_sentence_end(text: str, index: int) -> bool:
    return index >= 2 and text[index - 1].isspace() and text[index - 2] in ".!?"


def _after_white_space(text: str, index: int) -> bool:
    return text[index - 1].isspace()


_BREAK_RULES = (_after_blank_line, _after_line_break, _after_sentence_end, _after_white_space)


def plan_windows(
    text: str, *, size: int = WINDOW_CHARS, overlap: int = OVERLAP_CHARS
) -> tuple[Window, ...]:
    """Cut the text into windows that overlap, and cover every character.

    Every window but the last ends where the first of these rules finds a place in
    the last `overlap` characters, nearest the hard end first: just after a blank
    line, just after a line break, just after a sentence end (`.`, `!` or `?` and
    white space), just after white space. When no rule finds a place, it ends at
    `size`. Each next window starts at the start of a word at or before `overlap`
    characters before the end of the window before it, else exactly there.
    """

    if overlap < 1:
        raise ValueError("the overlap must be 1 or more")
    if size < 2 * overlap:
        raise ValueError("the size must be at least twice the overlap")
    length = len(text)
    windows: list[Window] = []
    start = 0
    while True:
        hard_end = start + size
        if hard_end >= length:
            windows.append(Window(start=start, end=length))
            return tuple(windows)
        end = hard_end
        found = False
        for rule in _BREAK_RULES:
            for index in range(hard_end, hard_end - overlap, -1):
                if rule(text, index):
                    end = index
                    found = True
                    break
            if found:
                break
        next_start = end - overlap
        for index in range(next_start, start, -1):
            if text[index - 1].isspace():
                next_start = index
                break
        windows.append(Window(start=start, end=end))
        start = next_start


def merge_hits(found: Sequence[tuple[Window, Sequence[Hit]]]) -> tuple[Hit, ...]:
    """Shift each window's hits into whole-text offsets and join the ones that overlap.

    Two hits of the same entity that share at least one character become one hit
    that runs from the earlier start to the later end. Hits that only touch stay
    apart. The result is sorted by start, then end, then entity.
    """

    shifted: list[Hit] = []
    for window, hits in found:
        for hit in hits:
            if not 0 <= hit.start < hit.end <= window.end - window.start:
                raise ValueError("a hit lies outside its window")
            shifted.append(
                Hit(start=hit.start + window.start, end=hit.end + window.start, entity=hit.entity)
            )
    shifted.sort(key=lambda hit: (hit.entity, hit.start, hit.end))
    joined: list[Hit] = []
    for hit in shifted:
        last = joined[-1] if joined else None
        shares_a_character = last is not None and last.entity == hit.entity and hit.start < last.end
        if last is not None and shares_a_character:
            joined[-1] = Hit(start=last.start, end=max(last.end, hit.end), entity=hit.entity)
        else:
            joined.append(hit)
    joined.sort(key=lambda hit: (hit.start, hit.end, hit.entity))
    return tuple(joined)
