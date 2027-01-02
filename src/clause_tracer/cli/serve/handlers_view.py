"""The view handler: every fact the review screen shows (S12B-M5-T0).

Input:   the context of the request and its params.
Output:  one `view` object, made by the engine's own labelling code.
Effects: none. It sends no AI record, no cost and no money key.
"""

from collections.abc import Mapping

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.checking.panel import TEMPLATES_PATH, law_line, load_templates
from clause_tracer.cli.ask_items import ask_items
from clause_tracer.cli.message_items import message_items
from clause_tracer.cli.message_state import labels_digest
from clause_tracer.cli.pipeline import AI_STEP_NAMES
from clause_tracer.cli.practice import PLANTED_POSITION, PLANTED_SHOULD_BE, is_practice
from clause_tracer.cli.serve.handlers_user import load_warning_reads
from clause_tracer.cli.serve.handlers_write import _ready_parts
from clause_tracer.cli.serve.params import need_review_id
from clause_tracer.cli.serve.session import Context
from clause_tracer.core import (
    ExtractionOutcome,
    Level,
    LinkMap,
    MatchResult,
    NothingFound,
    PositionCheck,
    WrittenBy,
    canonical_json_bytes,
    checked_count,
    counts_as_missing,
    without_why_notes,
)
from clause_tracer.core.ai import step_modes

_FIRST_LINE = 80


def _check(check: PositionCheck | None) -> dict[str, object] | None:
    if check is None:
        return None
    return {
        "decision": None if check.decision is None else check.decision.value,
        "your_label": None if check.your_label is None else check.your_label.value,
        "note": None if check.note is None else check.note.text,
    }


def _searches_of(match: MatchResult) -> list[str]:
    """The search names of a missing match; an unconfirmed match has none (S10B-M1-T6)."""

    return list(match.searches) if isinstance(match, NothingFound) else []


def _first_line(text: str) -> str:
    """The first 80 characters, cut at a space, with no ellipsis."""

    line = text[:_FIRST_LINE]
    if len(text) > _FIRST_LINE and " " in line:
        line = line[: line.rindex(" ")]
    return line


def get_review_view(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Every fact the review screen shows, from the stored review and its labels."""

    review_id = need_review_id(params)
    parts = _ready_parts(context, review_id)
    store = context.engine.store
    checks = store.load_position_checks(review_id)
    check_by_position = {check.position_id: check for check in checks}
    label_by_position = {label.position_id: label for label in parts.labels}
    order = {clause.id: index for index, clause in enumerate(parts.clauses)}
    clause_by_id = {clause.id: clause for clause in parts.clauses}

    positions: list[dict[str, object]] = []
    groups: dict[str, list[str]] = {
        Level.WALK_AWAY.value: [],
        Level.UNSURE.value: [],
        Level.ACCEPTABLE.value: [],
        Level.PREFERRED.value: [],
    }
    for position in parts.playbook.positions:
        label = label_by_position[position.id]
        evidence_ids = sorted(
            {evidence.clause_id for evidence in label.evidence},
            key=lambda clause_id: order.get(clause_id, len(order)),
        )
        first_clause = clause_by_id.get(evidence_ids[0]) if evidence_ids else None
        panel = next(
            (one for one in parts.panels if one.position_id == position.id),
            None,
        )
        groups[label.level.value].append(str(position.id))
        positions.append(
            {
                "position_id": str(position.id),
                "topic": position.topic,
                "type": position.type.value,
                "level": label.level.value,
                "reasons": [reason.value for reason in label.reasons],
                "written_by": label.written_by.value,
                "pencilled": label.written_by is WrittenBy.AI,
                "clause_ids": [str(clause_id) for clause_id in evidence_ids],
                "clause_number": None if first_clause is None else first_clause.number,
                "evidence": [
                    {
                        "clause_id": str(evidence.clause_id),
                        "start": evidence.quote.start,
                        "end": evidence.quote.end,
                    }
                    for evidence in label.evidence
                ],
                "panel": (
                    []
                    if panel is None
                    else [
                        {
                            "part": text.part.value,
                            "text": text.text,
                            "written_by": text.written_by.value,
                        }
                        for text in panel.parts
                    ]
                ),
                "check": _check(check_by_position.get(position.id)),
            }
        )

    counts = {name: len(ids) for name, ids in groups.items()}
    total = len(positions)
    position_ids = tuple(position.id for position in parts.playbook.positions)

    extract_record = store.load_latest_derived(review_id, "extract")
    extraction = (
        None
        if extract_record is None
        else decode(extract_record.output, ExtractionOutcome, part="derived")
    )
    link_record = store.load_latest_derived(review_id, "links")
    link_map = None if link_record is None else decode(link_record.output, LinkMap, part="derived")

    templates = load_templates(TEMPLATES_PATH)
    line = law_line(
        () if extraction is None else extraction.governing_laws,
        () if extraction is None else extraction.unconfirmed_law_clauses,
        templates,
        {clause.id: clause.number for clause in parts.clauses},
        {clause.id: clause.heading for clause in parts.clauses},
    )

    not_covered = []
    for item in parts.types.items:
        clause = clause_by_id.get(item.clause_id)
        text = "" if clause is None else parts.document.text[clause.span.start : clause.span.end]
        not_covered.append(
            {
                "clause_id": str(item.clause_id),
                "clause_type": item.clause_type,
                "first_line": _first_line(text),
            }
        )

    missing = [
        {
            "position_id": str(label_input.position.id),
            "topic": label_input.position.topic,
            "searches": _searches_of(label_input.match),
        }
        for label_input in parts.inputs
        if counts_as_missing(label_input.position, label_input.match)
    ]

    current = store.load_playbook(parts.row.playbook_id)
    same_playbook = current is not None and canonical_json_bytes(
        without_why_notes(current)
    ) == canonical_json_bytes(without_why_notes(parts.playbook))

    practice = is_practice(review_id)
    banner = None if same_playbook else "playbook_changed"
    modes = step_modes(store.load_records(review_id), steps=AI_STEP_NAMES)

    label_items = ask_items(inputs=parts.inputs, labels=parts.labels, clauses=parts.clauses)
    items = message_items(
        label_items=label_items,
        suggestions=store.load_suggestions(review_id),
        new_clauses=store.load_new_clauses(review_id),
        clauses=parts.clauses,
        text_of=lambda text: text,
    )

    topics = {str(position.id): position.topic for position in parts.playbook.positions}
    new_clauses = [
        {
            "position_id": str(clause.position_id),
            "topic": topics.get(str(clause.position_id), ""),
            "state": clause.state.value,
            "level": None if clause.level is None else clause.level.value,
            "text": clause.after.text,
            "written_by": clause.after.written_by.value,
            "instruction": None if clause.instruction is None else clause.instruction.text,
            "flags": [flag.value for flag in clause.flags],
        }
        for clause in store.load_new_clauses(review_id)
    ]
    return {
        "view": {
            "positions": positions,
            "groups": groups,
            "counts": counts,
            "checked": checked_count(position_ids, checks),
            "total": total,
            "unsure_heavy": counts[Level.UNSURE.value] * 2 > total,
            "law_line": {"text": line.text, "written_by": line.written_by.value},
            "not_covered": not_covered,
            "not_covered_read": store.load_not_covered_read(review_id) is not None,
            "missing": missing,
            "new_clauses": new_clauses,
            "read_first": {
                "hidden_text": bool(parts.document.hidden) and not practice,
                "hidden_count": 0 if practice else len(parts.document.hidden),
                "unloaded_documents": (
                    []
                    if link_map is None or practice
                    else [one.name for one in link_map.outside_documents]
                ),
                "unedited_starter": parts.playbook.starter and not practice,
                "read": [
                    {"warning": one.kind.value, "name": one.name}
                    for one in load_warning_reads(store, review_id)
                ],
            },
            "banner": "practice" if practice else banner,
            "practice": (
                {
                    "position_id": str(PLANTED_POSITION),
                    "should_be": PLANTED_SHOULD_BE.value,
                }
                if practice
                else None
            ),
            "private_modes": {step: mode.value for step, mode in modes.items()},
            "labels_digest": labels_digest(items),
        }
    }
