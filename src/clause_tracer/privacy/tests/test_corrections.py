"""Apply the user's changes to the privacy list (S9-M1-T2)."""

from collections.abc import Sequence

from clause_tracer.core import (
    Clause,
    CorrectionAction,
    PiiSource,
    PiiSuggestion,
    PlaceholderEntity,
    PlaceholderKind,
    PrivacyCorrection,
)
from clause_tracer.privacy import (
    apply_corrections,
    group_entities,
    regroup_entities,
)
from clause_tracer.privacy.tests.case_builder import make_case, span_of, suggestion

PERSON = PlaceholderKind.PERSON
COMPANY = PlaceholderKind.COMPANY
RULE = PiiSource.RULE
USER = PiiSource.USER
PARTY = PiiSource.PARTY_DETAILS


def _correction(action: CorrectionAction, kind: PlaceholderKind, *texts: str) -> PrivacyCorrection:
    return PrivacyCorrection(action=action, kind=kind, texts=texts)


def _read(text: str, suggestions: Sequence[PiiSuggestion]) -> list[tuple[str, str, str]]:
    return [(item.kind, item.source, text[item.span.start : item.span.end]) for item in suggestions]


def _apply(
    text: str,
    suggestions: Sequence[PiiSuggestion],
    corrections: Sequence[PrivacyCorrection],
    clauses: Sequence[Clause] = (),
) -> tuple[PiiSuggestion, ...]:
    return apply_corrections(text, suggestions, corrections, clauses)


def _entity_texts(text: str, entities: Sequence[PlaceholderEntity]) -> list[tuple[str, list[str]]]:
    return [
        (entity.id, [text[span.start : span.end] for span in entity.spans]) for entity in entities
    ]


def test_no_changes_gives_back_the_input() -> None:
    text = "Sarah Jones met Brightline Studio Ltd."
    case = make_case([text])
    suggestions = (
        suggestion(text, "Sarah Jones", PERSON, RULE),
        suggestion(text, "Brightline Studio Ltd", COMPANY, RULE),
    )

    assert _apply(text, suggestions, (), case.clauses) == suggestions
    entities = group_entities(case.document, suggestions)
    assert regroup_entities(case.document, entities, ()) == entities


def test_keep_removes_a_row_and_restore_brings_it_back() -> None:
    text = "Sarah Jones signs. Sarah Jones pays."
    suggestions = (
        suggestion(text, "Sarah Jones", PERSON, RULE, 1),
        suggestion(text, "Sarah Jones", PERSON, RULE, 2),
    )
    keep = _correction(CorrectionAction.KEEP, PERSON, "Sarah Jones")

    assert _apply(text, suggestions, (keep,)) == ()
    restore = _correction(CorrectionAction.RESTORE, PERSON, "Sarah Jones")
    assert _apply(text, suggestions, (keep, restore)) == suggestions


def test_keep_leaves_a_party_details_place() -> None:
    text = "Sarah Jones signs."
    party = suggestion(text, "Sarah Jones", PERSON, PARTY)
    keep = _correction(CorrectionAction.KEEP, PERSON, "Sarah Jones")

    assert _apply(text, (party,), (keep,)) == (party,)


def test_add_finds_a_name_in_capitals_and_across_a_line_break() -> None:
    add = _correction(CorrectionAction.ADD, COMPANY, "Brightline Studio Ltd")

    capitals = "BRIGHTLINE STUDIO LTD pays."
    assert _read(capitals, _apply(capitals, (), (add,))) == [
        (COMPANY, USER, "BRIGHTLINE STUDIO LTD")
    ]

    broken = "Brightline\nStudio Ltd signs."
    assert _read(broken, _apply(broken, (), (add,))) == [(COMPANY, USER, "Brightline\nStudio Ltd")]


def test_one_capital_word_does_not_match_a_small_letter() -> None:
    text = "Brightline and brightline."
    add = _correction(CorrectionAction.ADD, COMPANY, "Brightline")

    assert _read(text, _apply(text, (), (add,))) == [(COMPANY, USER, "Brightline")]


def test_add_does_not_match_a_longer_word() -> None:
    text = "Ann and Annual."
    add = _correction(CorrectionAction.ADD, PERSON, "Ann")

    assert _read(text, _apply(text, (), (add,))) == [(PERSON, USER, "Ann")]


def test_add_of_part_of_a_found_name_changes_nothing() -> None:
    text = "Sarah Jones signs."
    found = (suggestion(text, "Sarah Jones", PERSON, RULE),)
    add = _correction(CorrectionAction.ADD, PERSON, "Sarah")

    assert _apply(text, found, (add,)) == found


def test_keep_then_add_replaces_the_kept_text() -> None:
    text = "Brightline Studio Ltd signs."
    found = (suggestion(text, "Brightline Studio Ltd", COMPANY, RULE),)
    corrections = (
        _correction(CorrectionAction.KEEP, COMPANY, "Brightline Studio Ltd"),
        _correction(CorrectionAction.ADD, COMPANY, "Brightline"),
    )

    assert _read(text, _apply(text, found, corrections)) == [(COMPANY, USER, "Brightline")]


def test_add_of_a_longer_text_covers_the_found_name() -> None:
    text = "Sarah Jones Smith signs."
    found = (suggestion(text, "Sarah Jones", PERSON, RULE),)
    add = _correction(CorrectionAction.ADD, PERSON, "Sarah Jones Smith")

    assert _read(text, _apply(text, found, (add,))) == [(PERSON, USER, "Sarah Jones Smith")]


def test_add_over_a_party_details_name_keeps_it_hidden() -> None:
    text = "Sarah Jones signs."
    party = suggestion(text, "Sarah Jones", PERSON, PARTY)
    add = _correction(CorrectionAction.ADD, PERSON, "Jones")

    assert _apply(text, (party,), (add,)) == (party,)


def test_merge_gives_one_entity_and_the_numbers_close_up() -> None:
    text = "Sarah Jones met Tom Smith."
    case = make_case([text])
    entities = group_entities(
        case.document,
        (
            suggestion(text, "Sarah Jones", PERSON, RULE),
            suggestion(text, "Tom Smith", PERSON, RULE),
        ),
    )
    merge = _correction(CorrectionAction.MERGE, PERSON, "Sarah Jones", "Tom Smith")

    assert _entity_texts(text, regroup_entities(case.document, entities, (merge,))) == [
        ("person-1", ["Sarah Jones", "Tom Smith"])
    ]


def test_split_gives_two_entities() -> None:
    text = "Sarah Jones met Tom Smith."
    case = make_case([text])
    entities = (
        PlaceholderEntity(
            id="person-1",
            kind=PERSON,
            number=1,
            spans=(span_of(text, "Sarah Jones"), span_of(text, "Tom Smith")),
        ),
    )
    split = _correction(CorrectionAction.SPLIT, PERSON, "Tom Smith")

    assert _entity_texts(text, regroup_entities(case.document, entities, (split,))) == [
        ("person-1", ["Sarah Jones"]),
        ("person-2", ["Tom Smith"]),
    ]


def test_a_merge_or_split_whose_text_is_gone_changes_nothing() -> None:
    text = "Sarah Jones met Tom Smith."
    case = make_case([text])
    entities = group_entities(
        case.document,
        (
            suggestion(text, "Sarah Jones", PERSON, RULE),
            suggestion(text, "Tom Smith", PERSON, RULE),
        ),
    )

    merge = _correction(CorrectionAction.MERGE, PERSON, "Nobody Here")
    split = _correction(CorrectionAction.SPLIT, PERSON, "Nobody Here")
    assert regroup_entities(case.document, entities, (merge,)) == entities
    assert regroup_entities(case.document, entities, (split,)) == entities


def test_an_added_part_of_a_company_joins_its_entity() -> None:
    text = "Development Services Agreement. Services are provided."
    case = make_case([text])
    found = (suggestion(text, "Development Services Agreement", COMPANY, RULE),)
    add = _correction(CorrectionAction.ADD, COMPANY, "Services")

    applied = _apply(text, found, (add,))
    entities = group_entities(case.document, applied)

    assert _entity_texts(text, entities) == [
        ("company-1", ["Development Services Agreement", "Services"])
    ]


def test_a_typed_name_comes_back_after_keep_and_restore() -> None:
    text = "Foo Bar signs."
    add = _correction(CorrectionAction.ADD, PERSON, "Foo Bar")
    keep = _correction(CorrectionAction.KEEP, PERSON, "Foo Bar")
    restore = _correction(CorrectionAction.RESTORE, PERSON, "Foo Bar")

    assert _read(text, _apply(text, (), (add, keep))) == []
    assert _read(text, _apply(text, (), (add, keep, restore))) == [(PERSON, USER, "Foo Bar")]
