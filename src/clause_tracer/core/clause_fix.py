"""A hand fix of a wrong clause split (stage 12a, system design 3.4).

A fix names a character offset in the canonical contract text, not a clause
id, so renumbering after an earlier fix cannot change what a later fix means.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum


class ClauseFixKind(StrEnum):
    """The operations: join a clause to the one before it, split one, move a start, or undo."""

    JOIN = "join"
    SPLIT = "split"
    MOVE = "move"
    UNDO = "undo"


@dataclass(frozen=True, slots=True, kw_only=True)
class ClauseFix:
    """One fix: a kind and a character offset in `Document.text`.

    A `MOVE` carries the new start: the clause that holds the offset starts there, and
    keeps its id and its number. An `UNDO` carries the offset of the fix that it takes back.
    """

    kind: ClauseFixKind
    offset: int

    def __post_init__(self) -> None:
        if self.offset < 1:
            raise ValueError("offset must be 1 or more")


def fixes_in_force(fixes: Sequence[ClauseFix]) -> tuple[ClauseFix, ...]:
    """The joins and splits that stay after every undo, in the order the user made them.

    Raises: ValueError for an undo with no fix before it, or with another offset than the
            last fix that is still in force.
    """

    kept: list[ClauseFix] = []
    for fix in fixes:
        if fix.kind is not ClauseFixKind.UNDO:
            kept.append(fix)
        elif kept and kept[-1].offset == fix.offset:
            kept.pop()
        else:
            raise ValueError("the undo does not match the last fix")
    return tuple(kept)
