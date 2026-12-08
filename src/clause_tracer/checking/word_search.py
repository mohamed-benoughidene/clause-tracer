"""The word search: the starter keywords over the wide fold (S8-M4-T4).

A position's word list finds the clauses that hold one of its words as a
whole word or phrase. A weak word finds nothing alone: it needs a second,
different word of the same list in the same clause.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from clause_tracer.core import ClauseId, PositionId, fold_for_matching

_WHOLE_WORD_BEFORE: Final[str] = r"(?<!\w)"
_WHOLE_WORD_AFTER: Final[str] = r"(?!\w)"


@dataclass(frozen=True, slots=True, kw_only=True)
class WordList:
    """The search words of one position.

    `words` are whole words or phrases. `weak_words` count only together
    with a second, different word of the same list.
    """

    words: tuple[str, ...]
    weak_words: tuple[str, ...]


def _fold(text: str) -> str:
    return fold_for_matching(text).text


def _pattern(word: str) -> re.Pattern[str]:
    folded = _fold(word)
    return re.compile(f"{_WHOLE_WORD_BEFORE}{re.escape(folded)}{_WHOLE_WORD_AFTER}")


def _patterns(word_list: WordList) -> tuple[tuple[str, re.Pattern[str]], ...]:
    folded_words = (*word_list.words, *word_list.weak_words)
    return tuple((word, _pattern(word)) for word in folded_words)


def _matched_words(text: str, patterns: tuple[tuple[str, re.Pattern[str]], ...]) -> frozenset[str]:
    return frozenset(word for word, pattern in patterns if pattern.search(text))


def _is_hit(
    text: str, word_list: WordList, patterns: tuple[tuple[str, re.Pattern[str]], ...]
) -> bool:
    matched = _matched_words(text, patterns)
    if any(word in matched for word in word_list.words):
        return True
    for weak in word_list.weak_words:
        if weak in matched and any(other != weak for other in matched):
            return True
    return False


def word_hits(
    clauses: Sequence[tuple[ClauseId, str]],
    lists: Mapping[PositionId, WordList],
) -> dict[PositionId, tuple[ClauseId, ...]]:
    """The clauses each position's word list hits, in clause order.

    Input:   the clauses with their text, in document order, and one word
             list for each position that has one.
    Output:  one entry for each position with a list; a position with no
             list gets no key. The clause ids are in the order of `clauses`.
    Effects: none. No AI call.
    """

    folded = tuple((clause_id, _fold(text)) for clause_id, text in clauses)
    hits: dict[PositionId, tuple[ClauseId, ...]] = {}
    for position_id, word_list in lists.items():
        patterns = _patterns(word_list)
        hits[position_id] = tuple(
            clause_id for clause_id, text in folded if _is_hit(text, word_list, patterns)
        )
    return hits
