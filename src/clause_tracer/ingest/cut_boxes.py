"""Find a clause that ends in the middle of a sentence (S12C-M4-T3).

Input:   the document and its clauses.
Output:  one `CutBox` for each pair of clauses where the cut is certain.
Raises:  nothing.
Effects: none.

The rule is narrow on purpose: a wrong hint sends the user to a box that is right. The
owner's table `tests/tables/cut_boxes.toml` holds the expected answers.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from clause_tracer.core import Clause, ClauseId, Document

# Only plain decimal numbers: items such as (a) and (i) start with a small letter by custom.
DECIMAL_NUMBER: Final = re.compile(r"\d+(\.\d+)*\.?")
# A shorter text may be a heading, which ends with no full stop.
FEWEST_WORDS: Final = 5
# A list may end its items with one of these words and go on in the next clause.
LIST_WORDS: Final = frozenset({"and", "or", "but"})


@dataclass(frozen=True, slots=True, kw_only=True)
class CutBox:
    """Two clauses that share one sentence.

    `offset` is the start of the second sentence of the second clause: a `MOVE` there makes
    the shared sentence whole. `words` is the part of it that belongs to the first clause.
    """

    before: ClauseId
    after: ClauseId
    offset: int
    words: str


def _body_start(text: str, clause: Clause) -> int:
    """Where the words of a numbered clause start, after its printed number."""
    start = clause.span.start
    if clause.number is not None and text.startswith(clause.number, start):
        start += len(clause.number)
    while start < clause.span.end and (text[start].isspace() or text[start] == "."):
        start += 1
    return start


def _ends_inside_a_sentence(body: str) -> bool:
    """True for enough words that end with a letter, so never a page number."""
    words = body.split()
    if len(words) < FEWEST_WORDS:
        return False
    return words[-1][-1].isalpha() and words[-1].lower() not in LIST_WORDS


def _are_neighbours(before: Clause, after: Clause) -> bool:
    """True for two clauses of one level that both print a plain decimal number."""
    return before.level == after.level and all(
        clause.number is not None and DECIMAL_NUMBER.fullmatch(clause.number) is not None
        for clause in (before, after)
    )


def find_cut_boxes(document: Document, clauses: Sequence[Clause]) -> tuple[CutBox, ...]:
    """Every pair of clauses next to each other that cut one sentence in two.

    A second clause with one sentence only is left out: moving its start would empty it.
    """
    text = document.text
    found = []
    for before, after in zip(clauses, clauses[1:], strict=False):
        if not _are_neighbours(before, after) or len(after.sentences) < 2:
            continue
        start = _body_start(text, after)
        starts_small = text[start].islower()
        body_before = text[_body_start(text, before) : before.span.end]
        if not (starts_small and _ends_inside_a_sentence(body_before)):
            continue
        offset = after.sentences[1].span.start
        found.append(
            CutBox(
                before=before.id,
                after=after.id,
                offset=offset,
                words=text[start:offset].strip(),
            )
        )
    return tuple(found)
