"""A hand fix of a wrong clause split (stage 12a, system design 3.4).

A fix names a character offset in the canonical contract text, not a clause
id, so renumbering after an earlier fix cannot change what a later fix means.
"""

from dataclasses import dataclass
from enum import StrEnum


class ClauseFixKind(StrEnum):
    """The two operations: join a clause to the one before it, or split one."""

    JOIN = "join"
    SPLIT = "split"


@dataclass(frozen=True, slots=True, kw_only=True)
class ClauseFix:
    """One fix: a kind and a character offset in `Document.text`."""

    kind: ClauseFixKind
    offset: int

    def __post_init__(self) -> None:
        if self.offset < 1:
            raise ValueError("offset must be 1 or more")
