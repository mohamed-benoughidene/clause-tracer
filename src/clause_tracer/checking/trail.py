"""The evidence trail of one label (S8-M5-T4).

What the quoted clause reaches: the clauses its cross-references name, the
definitions it uses, the overrides that touch it or name its position, and
the documents that are not loaded. `cli` passes the link map and the subject
map in, because `checking` cannot import `links` or `privacy`.

The clause-of-span rule here is the same ten-line rule as
`links.clause_of_span`. It is written twice on purpose, to keep the modules
independent; a `cli` test asserts that both give the same answer.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from clause_tracer.core import (
    Clause,
    ClauseId,
    Evidence,
    LinkMap,
    OutsideDocument,
    Override,
    PositionId,
    Span,
)

MAX_DEPTH = 3


@dataclass(frozen=True, slots=True, kw_only=True)
class EvidenceTrail:
    """What one label's evidence reaches.

    clause_ids holds the quoted clause and every clause its trail reaches,
    in document order. definitions holds the definition spans of the terms
    used in the quoted clause. overrides holds the overrides that join the
    trail, and outside_documents the documents that are not loaded.
    """

    clause_ids: tuple[ClauseId, ...]
    definitions: tuple[Span, ...]
    overrides: tuple[Override, ...]
    outside_documents: tuple[OutsideDocument, ...]


def _clause_of(clauses: Sequence[Clause], span: Span) -> ClauseId | None:
    """The smallest clause that contains the span (the deepest level), or None."""

    containing = [
        clause
        for clause in clauses
        if clause.span.start <= span.start and span.end <= clause.span.end
    ]
    if not containing:
        return None
    smallest = min(
        containing,
        key=lambda clause: (-clause.level, clause.span.end - clause.span.start),
    )
    return smallest.id


def _reached_clauses(
    start: ClauseId, link_map: LinkMap, clauses: Sequence[Clause]
) -> tuple[ClauseId, ...]:
    """The start clause and every clause its references reach, to depth 3."""

    known = {clause.id for clause in clauses}
    reached: set[ClauseId] = {start}
    frontier: set[ClauseId] = {start}
    for _ in range(MAX_DEPTH):
        following: set[ClauseId] = set()
        for reference in link_map.references:
            target = reference.target
            if target is None or target not in known:
                continue
            source = _clause_of(clauses, reference.source)
            if source in frontier and target not in reached:
                following.add(target)
        reached |= following
        frontier = following
        if not frontier:
            break
    return tuple(clause.id for clause in clauses if clause.id in reached)


def build_trail(
    *,
    evidence: Evidence,
    link_map: LinkMap,
    clauses: Sequence[Clause],
    subject_of: Mapping[ClauseId, frozenset[PositionId]],
    position_id: PositionId,
) -> EvidenceTrail:
    """Build the trail of one evidence.

    Input:   the confirmed evidence; the document's link map; its clauses;
             the positions of each clause that a match named; the position
             of the label.
    Output:  EvidenceTrail. It holds the quoted clause and every clause its
             cross-references reach to depth 3, the definitions of the terms
             used inside the quoted clause, every override whose target is in
             the trail or has no target and that overrides its target or is
             subject to this position, and every outside document whose
             evidence lies in a trail clause. An unknown clause or target is
             dropped.
    Raises:  nothing.
    Effects: none (T1).
    """

    known = {clause.id for clause in clauses}
    if evidence.clause_id not in known:
        return EvidenceTrail(
            clause_ids=(),
            definitions=(),
            overrides=(),
            outside_documents=(),
        )
    reached = _reached_clauses(evidence.clause_id, link_map, clauses)
    reached_set = frozenset(reached)
    quoted = next(clause for clause in clauses if clause.id == evidence.clause_id)
    definitions = tuple(
        dict.fromkeys(
            term.definition
            for term in link_map.terms
            if any(
                quoted.span.start <= use.start and use.end <= quoted.span.end for use in term.uses
            )
        )
    )
    overrides = tuple(
        override
        for override in link_map.overrides
        if (override.target in reached_set or override.target is None)
        and (
            override.overrides_target
            or position_id in subject_of.get(override.clause_id, frozenset())
        )
    )
    outside_documents = tuple(
        item
        for item in link_map.outside_documents
        if _clause_of(clauses, item.evidence) in reached_set
    )
    return EvidenceTrail(
        clause_ids=reached,
        definitions=definitions,
        overrides=overrides,
        outside_documents=outside_documents,
    )
