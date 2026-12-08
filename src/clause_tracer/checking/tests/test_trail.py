"""The evidence trail of one label (S8-M5-T4)."""

from clause_tracer.checking.trail import EvidenceTrail, build_trail
from clause_tracer.core import (
    Clause,
    ClauseId,
    CrossReference,
    DefinedTerm,
    Evidence,
    LinkMap,
    OutsideDocument,
    Override,
    PositionId,
    Sentence,
    SentenceId,
    Span,
)


def _clause(clause_id: str, start: int, end: int, *, level: int = 1) -> Clause:
    return Clause(
        id=ClauseId(clause_id),
        number=None,
        heading=None,
        level=level,
        parent_id=None,
        span=Span(start=start, end=end),
        numbering_source="test",
        sentences=(Sentence(id=SentenceId(f"{clause_id}.s1"), span=Span(start=start, end=end)),),
    )


def _link_map(
    *,
    references: tuple[CrossReference, ...] = (),
    terms: tuple[DefinedTerm, ...] = (),
    overrides: tuple[Override, ...] = (),
    outside_documents: tuple[OutsideDocument, ...] = (),
) -> LinkMap:
    return LinkMap(
        references=references,
        terms=terms,
        overrides=overrides,
        outside_documents=outside_documents,
        undefined_terms=(),
    )


def _evidence(clause_id: str, start: int, end: int) -> Evidence:
    return Evidence(
        clause_id=ClauseId(clause_id),
        sentence_ids=(SentenceId(f"{clause_id}.s1"),),
        quote=Span(start=start, end=end),
        placed=True,
    )


def _trail(
    link_map: LinkMap,
    clauses: tuple[Clause, ...],
    *,
    evidence: Evidence | None = None,
    subject_of: dict[ClauseId, frozenset[PositionId]] | None = None,
) -> EvidenceTrail:
    return build_trail(
        evidence=evidence or _evidence("c1", 1, 3),
        link_map=link_map,
        clauses=clauses,
        subject_of=subject_of or {},
        position_id=PositionId("p1"),
    )


def test_the_quoted_clause_is_in_its_own_trail() -> None:
    trail = _trail(_link_map(), (_clause("c1", 0, 10),))
    assert trail.clause_ids == (ClauseId("c1"),)


def test_a_cross_reference_adds_its_target() -> None:
    link_map = _link_map(
        references=(CrossReference(source=Span(start=1, end=2), target=ClauseId("c2")),)
    )
    trail = _trail(link_map, (_clause("c1", 0, 10), _clause("c2", 10, 20)))
    assert trail.clause_ids == (ClauseId("c1"), ClauseId("c2"))


def test_depth_is_limited_to_three() -> None:
    clauses = tuple(_clause(f"c{number}", number * 10, number * 10 + 10) for number in range(1, 6))
    link_map = _link_map(
        references=tuple(
            CrossReference(
                source=Span(start=number * 10 + 1, end=number * 10 + 2),
                target=ClauseId(f"c{number + 1}"),
            )
            for number in range(1, 5)
        )
    )
    trail = _trail(link_map, clauses)
    assert ClauseId("c4") in trail.clause_ids
    assert ClauseId("c5") not in trail.clause_ids


def test_a_cycle_does_not_loop() -> None:
    link_map = _link_map(
        references=(
            CrossReference(source=Span(start=1, end=2), target=ClauseId("c2")),
            CrossReference(source=Span(start=11, end=12), target=ClauseId("c1")),
        )
    )
    trail = _trail(link_map, (_clause("c1", 0, 10), _clause("c2", 10, 20)))
    assert trail.clause_ids == (ClauseId("c1"), ClauseId("c2"))


def test_a_definition_used_in_the_clause_is_added() -> None:
    link_map = _link_map(
        terms=(
            DefinedTerm(
                term="Fees",
                definition=Span(start=100, end=110),
                uses=(Span(start=2, end=6),),
            ),
        )
    )
    trail = _trail(link_map, (_clause("c1", 0, 10),))
    assert trail.definitions == (Span(start=100, end=110),)


def test_an_override_with_a_target_in_the_trail_is_added() -> None:
    override = Override(
        clause_id=ClauseId("c9"),
        target=ClauseId("c1"),
        overrides_target=True,
        evidence=Span(start=90, end=95),
    )
    trail = _trail(_link_map(overrides=(override,)), (_clause("c1", 0, 10),))
    assert trail.overrides == (override,)


def test_an_override_that_names_this_positions_subject_is_added() -> None:
    override = Override(
        clause_id=ClauseId("c2"),
        target=ClauseId("c1"),
        overrides_target=False,
        evidence=Span(start=11, end=12),
    )
    trail = _trail(
        _link_map(overrides=(override,)),
        (_clause("c1", 0, 10), _clause("c2", 10, 20)),
        subject_of={ClauseId("c2"): frozenset({PositionId("p1")})},
    )
    assert trail.overrides == (override,)


def test_an_override_of_another_position_is_not_added() -> None:
    override = Override(
        clause_id=ClauseId("c2"),
        target=ClauseId("c1"),
        overrides_target=False,
        evidence=Span(start=11, end=12),
    )
    trail = _trail(
        _link_map(overrides=(override,)),
        (_clause("c1", 0, 10), _clause("c2", 10, 20)),
        subject_of={ClauseId("c2"): frozenset({PositionId("p2")})},
    )
    assert trail.overrides == ()


def test_a_targetless_override_joins_every_trail() -> None:
    override = Override(
        clause_id=ClauseId("c9"),
        target=None,
        overrides_target=True,
        evidence=Span(start=90, end=95),
    )
    trail = _trail(_link_map(overrides=(override,)), (_clause("c1", 0, 10),))
    assert trail.overrides == (override,)


def test_an_outside_document_in_a_trail_clause_is_added() -> None:
    outside = OutsideDocument(name="Master Agreement", evidence=Span(start=12, end=18))
    link_map = _link_map(
        references=(CrossReference(source=Span(start=1, end=2), target=ClauseId("c2")),),
        outside_documents=(outside,),
    )
    trail = _trail(link_map, (_clause("c1", 0, 10), _clause("c2", 10, 20)))
    assert trail.outside_documents == (outside,)


def test_an_unknown_target_is_dropped() -> None:
    link_map = _link_map(
        references=(CrossReference(source=Span(start=1, end=2), target=ClauseId("c99")),)
    )
    trail = _trail(link_map, (_clause("c1", 0, 10),))
    assert trail.clause_ids == (ClauseId("c1"),)
