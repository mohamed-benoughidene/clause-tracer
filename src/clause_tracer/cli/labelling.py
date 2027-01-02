"""The label inputs of one review (S8-M6-T5).

`cli` joins the steps' outputs into the `LabelInput` bundle of each
position, and fills `outside_documents` from the evidence trail, because
`core` cannot import `links` or `checking`.
"""

import dataclasses
from collections.abc import Sequence

from clause_tracer.checking.trail import build_trail
from clause_tracer.core import (
    CallFailed,
    CheckedValue,
    Clause,
    ClauseId,
    Evidence,
    ExtractionOutcome,
    JudgedLevel,
    JudgeOutcome,
    LabelInput,
    LinkMap,
    MatchFound,
    MatchOutcome,
    MatchResult,
    MatchUnconfirmed,
    OutsideDocument,
    Playbook,
    PositionId,
)


def _subject_of(matches: MatchOutcome) -> dict[ClauseId, frozenset[PositionId]]:
    """The positions that each clause's match names, as M5 built it."""

    found: dict[ClauseId, set[PositionId]] = {}
    for item in matches.matches:
        result = item.result
        if isinstance(result, MatchFound):
            clause_ids = result.clause_ids
        elif isinstance(result, MatchUnconfirmed):
            clause_ids = result.clauses_to_read
        else:
            continue
        for clause_id in clause_ids:
            found.setdefault(clause_id, set()).add(item.position_id)
    return {clause_id: frozenset(ids) for clause_id, ids in found.items()}


def _outside_documents(
    evidence: Evidence | None,
    *,
    link_map: LinkMap,
    clauses: Sequence[Clause],
    subject_of: dict[ClauseId, frozenset[PositionId]],
    position_id: PositionId,
) -> tuple[OutsideDocument, ...]:
    """The outside documents of one evidence's trail, or none."""

    if evidence is None:
        return ()
    trail = build_trail(
        evidence=evidence,
        link_map=link_map,
        clauses=clauses,
        subject_of=subject_of,
        position_id=position_id,
    )
    return trail.outside_documents


def _places_of(level: JudgedLevel) -> tuple[Evidence, ...]:
    """Where the trail of a judged level starts: the clause of its quote, and the clause it names.

    The two can differ (S10B-M4-T2). A document that is not loaded counts when
    either clause refers to it.
    """

    if level.evidence is None:
        return ()
    if level.evidence.clause_id == level.clause_id:
        return (level.evidence,)
    return (level.evidence, dataclasses.replace(level.evidence, clause_id=level.clause_id))


def label_inputs(
    *,
    playbook: Playbook,
    matches: MatchOutcome,
    extraction: ExtractionOutcome,
    judged: JudgeOutcome,
    link_map: LinkMap,
    clauses: Sequence[Clause],
) -> tuple[LabelInput, ...]:
    """One `LabelInput` for each position of the playbook, in playbook order.

    Input:   the playbook; the match, extract and judge outcomes; the link map;
             the clause records.
    Output:  the label inputs. A position whose extract or judge call failed
             twice gets `CallFailed`, never its old match result. Outside
             documents come from the trail of every evidence, and of the clause that a
             judged level names, with no repeats.
    Raises:  KeyError when a position has no match result.
    Effects: none (T1).
    """

    by_match = {item.position_id: item.result for item in matches.matches}
    values: dict[PositionId, list[CheckedValue]] = {}
    for value in extraction.values:
        values.setdefault(value.position_id, []).append(value)
    levels: dict[PositionId, list[JudgedLevel]] = {}
    for level in judged.judged:
        levels.setdefault(level.position_id, []).append(level)
    failed = set(extraction.failed_positions) | set(judged.failed_positions)
    subject_of = _subject_of(matches)
    inputs: list[LabelInput] = []
    for position in playbook.positions:
        match: MatchResult
        if position.id in failed:
            match = CallFailed(code="reply_broken_twice")
        else:
            match = by_match[position.id]
        outside: list[OutsideDocument] = []
        for value in values.get(position.id, ()):
            outside.extend(
                _outside_documents(
                    value.evidence,
                    link_map=link_map,
                    clauses=clauses,
                    subject_of=subject_of,
                    position_id=position.id,
                )
            )
        for level in levels.get(position.id, ()):
            for place in _places_of(level):
                outside.extend(
                    _outside_documents(
                        place,
                        link_map=link_map,
                        clauses=clauses,
                        subject_of=subject_of,
                        position_id=position.id,
                    )
                )
        inputs.append(
            LabelInput(
                position=position,
                match=match,
                values=tuple(values.get(position.id, ())),
                judged=tuple(levels.get(position.id, ())),
                outside_documents=tuple(dict.fromkeys(outside)),
            )
        )
    return tuple(inputs)
