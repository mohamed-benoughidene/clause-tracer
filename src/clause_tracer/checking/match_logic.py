"""Joining the three searches and deciding one position's match (S8-M4-T5).

Pure code with no AI call. The pair check's answers arrive from the caller,
which asks the AI; this module only weighs them.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from clause_tracer.core import (
    ClauseId,
    MatchFound,
    MatchUnconfirmed,
    NothingFound,
    PositionId,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Candidates:
    """The clauses of one position that the searches named.

    `agreed` are named by both AI passes; `disputed` are every other clause
    named by any search, and each one needs a pair check.
    """

    agreed: tuple[ClauseId, ...]
    disputed: tuple[ClauseId, ...]


def join_searches(
    position_pass: Sequence[ClauseId],
    clause_pass: Sequence[ClauseId],
    word_hits: Sequence[ClauseId],
    *,
    order: Sequence[ClauseId],
) -> Candidates:
    """Join the three searches into agreed and disputed clauses.

    Input:   the clause ids named by the position pass, the clause pass and
             the word list, and `order`: every clause id of the contract in
             document order (ids are opaque, so they cannot be sorted).
    Output:  `Candidates`. `agreed` holds the clauses in both AI passes;
             `disputed` holds every other clause named by any of the three.
             Both tuples follow `order`.
    Effects: none.
    """

    position = frozenset(position_pass)
    clause = frozenset(clause_pass)
    named = position | clause | frozenset(word_hits)
    agreed = position & clause
    return Candidates(
        agreed=tuple(item for item in order if item in agreed),
        disputed=tuple(item for item in order if item in named and item not in agreed),
    )


def decide_position(
    position_id: PositionId,
    *,
    agreed: Sequence[ClauseId],
    answers: Mapping[ClauseId, tuple[bool, ...]],
    searches: tuple[str, ...],
    order: Sequence[ClauseId],
) -> MatchFound | NothingFound | MatchUnconfirmed:
    """The match result of one position, from the candidates and the answers.

    Input:   the position id; the agreed clauses; the pair check answers of
             each disputed clause (an empty list is no answer); the names of
             the searches that ran; the document order of the clause ids.
    Output:  `MatchFound` with the agreed and confirmed clauses in document
             order, `MatchUnconfirmed` with the disputed clauses when none is
             confirmed, or `NothingFound` with the search names when no
             search named a clause.
    Effects: none.
    """

    agreed_set = frozenset(agreed)
    confirmed = frozenset(clause for clause, given in answers.items() if any(given))
    disputed = tuple(clause for clause in order if clause in answers)
    if not agreed_set and not confirmed and not disputed:
        return NothingFound(position_id=position_id, searches=searches)
    if not agreed_set and not confirmed:
        return MatchUnconfirmed(position_id=position_id, clauses_to_read=disputed)
    found = tuple(clause for clause in order if clause in agreed_set or clause in confirmed)
    return MatchFound(position_id=position_id, clause_ids=found)
