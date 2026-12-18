"""The reference check of a rewrite (S11-M3-T3)."""

import dataclasses
from collections import Counter
from collections.abc import Sequence

from clause_tracer.core import Clause, ClauseId, Document, LinkMap, Span, SuggestionFlag
from clause_tracer.ingest import split_clauses
from clause_tracer.links import map_links


def _inside(span: Span, clause: Clause) -> bool:
    return clause.span.start <= span.start and span.end <= clause.span.end


def _references_of(link_map: LinkMap, clause: Clause) -> Counter[ClauseId | None]:
    return Counter(
        reference.target for reference in link_map.references if _inside(reference.source, clause)
    )


def _terms_of(document: Document, link_map: LinkMap, clause: Clause) -> Counter[str]:
    return Counter(
        document.text[term.definition.start : term.definition.end].strip()
        for term in link_map.terms
        if _inside(term.definition, clause)
    )


def reference_flags(
    *, document: Document, clauses: Sequence[Clause], clause_id: ClauseId, new_text: str
) -> tuple[SuggestionFlag, ...]:
    """The flags of one rewrite from the links of the contract.

    Input:   the document; its clauses; the id of the clause to swap; the new
             text of that clause, with the real names put back.
    Output:  the flags, in `SuggestionFlag` member order, no repeat:
             CLAUSES_CHANGED when the swapped text splits into other clauses,
             or into the same clauses with another span for this one (then no
             other flag is given); REFERENCE_DROPPED when the clause
             loses a reference to a clause that exists; REFERENCE_UNKNOWN when
             it gains a reference to no clause; TERM_DROPPED when it loses the
             definition of a term. References and terms are counted by target
             and by term, never by place.
    Raises:  ValueError when the id is not in the clauses.
    Effects: none.
    """

    old_clause = next((clause for clause in clauses if clause.id == clause_id), None)
    if old_clause is None:
        raise ValueError(f"no clause {clause_id}")
    old_span = old_clause.span
    text = document.text[: old_span.start] + new_text + document.text[old_span.end :]
    swapped = dataclasses.replace(document, text=text)
    new_clauses = split_clauses(swapped)
    same_ids = [clause.id for clause in new_clauses] == [clause.id for clause in clauses]
    new_clause = next((clause for clause in new_clauses if clause.id == clause_id), None)
    expected_span = Span(start=old_span.start, end=old_span.start + len(new_text))
    still_one_clause = same_ids and new_clause is not None and new_clause.span == expected_span
    if new_clause is None or not still_one_clause:
        return (SuggestionFlag.CLAUSES_CHANGED,)
    before_map = map_links(document, tuple(clauses))
    after_map = map_links(swapped, new_clauses)
    before = _references_of(before_map, old_clause)
    after = _references_of(after_map, new_clause)
    flags: list[SuggestionFlag] = []
    dropped = any(after[target] < count for target, count in before.items() if target is not None)
    if dropped:
        flags.append(SuggestionFlag.REFERENCE_DROPPED)
    if after[None] > before[None]:
        flags.append(SuggestionFlag.REFERENCE_UNKNOWN)
    terms_before = _terms_of(document, before_map, old_clause)
    terms_after = _terms_of(swapped, after_map, new_clause)
    if any(terms_after[term] < count for term, count in terms_before.items()):
        flags.append(SuggestionFlag.TERM_DROPPED)
    return tuple(flags)
