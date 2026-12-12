"""Apply the user's changes to the privacy list.

Input:   the found suggestions or entities, and the saved changes in order.
Output:  new suggestions or entities. The saved changes are never edited.
Effects: none (pure; Constitution T1).
"""

from collections.abc import Sequence

from clause_tracer.core import (
    Clause,
    CorrectionAction,
    Document,
    PiiSource,
    PiiSuggestion,
    PlaceholderEntity,
    PlaceholderKind,
    PrivacyCorrection,
    Span,
    fold_for_matching,
)
from clause_tracer.privacy._match import find_word
from clause_tracer.privacy.names import fold_text
from clause_tracer.privacy.resolve import resolve_overlaps, sentence_starts, split_at_sentences

type _Key = tuple[PlaceholderKind, str]


def _key(kind: PlaceholderKind, text: str) -> _Key:
    return kind, fold_text(" ".join(text.split()))


def find_typed(text: str, typed: str) -> tuple[Span, ...]:
    """Every whole-word place of a typed text in the contract.

    Case does not matter, except that one word typed with a capital only matches
    places that start with a capital.
    """

    words = typed.split()
    spans = find_word(fold_for_matching(text), fold_for_matching(" ".join(words)).text)
    if len(words) == 1 and words[0][0].isupper():
        return tuple(span for span in spans if text[span.start].isupper())
    return spans


def kept_rows(
    corrections: Sequence[PrivacyCorrection],
) -> tuple[tuple[PlaceholderKind, tuple[str, ...]], ...]:
    """The rows the user left in the contract, in the order they were kept."""

    rows: list[tuple[PlaceholderKind, tuple[str, ...]]] = []
    for change in corrections:
        keys = {_key(change.kind, text) for text in change.texts}
        if change.action is CorrectionAction.KEEP:
            rows.append((change.kind, change.texts))
        elif change.action is CorrectionAction.RESTORE:
            rows = [row for row in rows if {_key(row[0], one) for one in row[1]} != keys]
        elif change.action is CorrectionAction.ADD:
            rows = [
                (kind, left)
                for kind, texts in rows
                if (left := tuple(one for one in texts if _key(kind, one) not in keys))
            ]
    return tuple(rows)


def _added(corrections: Sequence[PrivacyCorrection]) -> tuple[tuple[PlaceholderKind, str], ...]:
    added: dict[_Key, tuple[PlaceholderKind, str]] = {}
    typed: dict[_Key, tuple[PlaceholderKind, str]] = {}
    for change in corrections:
        for text in change.texts:
            key = _key(change.kind, text)
            if change.action is CorrectionAction.ADD:
                typed[key] = added[key] = (change.kind, text)
            elif change.action is CorrectionAction.KEEP:
                added.pop(key, None)
            elif change.action is CorrectionAction.RESTORE and key in typed:
                added[key] = typed[key]
    return tuple(added.values())


def apply_corrections(
    text: str,
    suggestions: Sequence[PiiSuggestion],
    corrections: Sequence[PrivacyCorrection],
    clauses: Sequence[Clause],
) -> tuple[PiiSuggestion, ...]:
    """Remove what the user kept, then add what the user typed.

    A typed place that lies wholly inside a found place adds nothing, so adding
    a part of a found name does not cut that name in two.
    """

    kept = {_key(kind, one) for kind, texts in kept_rows(corrections) for one in texts}
    found = [
        item
        for item in suggestions
        if item.source is PiiSource.PARTY_DETAILS
        or _key(item.kind, text[item.span.start : item.span.end]) not in kept
    ]
    typed = [
        PiiSuggestion(span=span, kind=kind, source=PiiSource.USER)
        for kind, one in _added(corrections)
        for span in find_typed(text, one)
        if not any(item.span.start <= span.start and span.end <= item.span.end for item in found)
    ]
    resolved = resolve_overlaps(text, (*found, *typed))
    return split_at_sentences(text, resolved, sentence_starts(clauses))


def regroup_entities(
    document: Document,
    entities: Sequence[PlaceholderEntity],
    corrections: Sequence[PrivacyCorrection],
) -> tuple[PlaceholderEntity, ...]:
    """Apply the merges and splits in order, then number the entities again."""

    def key_of(kind: PlaceholderKind, span: Span) -> _Key:
        return _key(kind, document.text[span.start : span.end])

    groups = [(entity.kind, list(entity.spans)) for entity in entities]
    for change in corrections:
        keys = {_key(change.kind, one) for one in change.texts}
        if change.action is CorrectionAction.MERGE:
            hit = [
                index
                for index, (kind, spans) in enumerate(groups)
                if kind is change.kind and any(key_of(kind, span) in keys for span in spans)
            ]
            if len(hit) < 2:
                continue
            union = [span for index in hit for span in groups[index][1]]
            groups[hit[0]] = (change.kind, union)
            groups = [group for index, group in enumerate(groups) if index not in hit[1:]]
        elif change.action is CorrectionAction.SPLIT:
            new_groups: list[tuple[PlaceholderKind, list[Span]]] = []
            for kind, spans in groups:
                taken = [
                    span for span in spans if kind is change.kind and key_of(kind, span) in keys
                ]
                rest = [span for span in spans if span not in taken]
                new_groups.extend((kind, part) for part in (rest, taken) if part)
            groups = new_groups

    result: list[PlaceholderEntity] = []
    numbers: dict[PlaceholderKind, int] = {}
    ordered = sorted(groups, key=lambda group: min(span.start for span in group[1]))
    for kind, spans in ordered:
        numbers[kind] = numbers.get(kind, 0) + 1
        result.append(
            PlaceholderEntity(
                id=f"{kind.value}-{numbers[kind]}",
                kind=kind,
                number=numbers[kind],
                spans=tuple(sorted(spans, key=lambda span: span.start)),
            )
        )
    return tuple(result)
