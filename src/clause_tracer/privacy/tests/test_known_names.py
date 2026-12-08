"""Known names replaced in typed text (S8-M3-T2)."""

from clause_tracer.core import PlaceholderEntity, PlaceholderKind, Span
from clause_tracer.privacy import NameReplacement, replace_known_names


def entity(
    identifier: str,
    kind: PlaceholderKind,
    number: int,
    *spans: tuple[int, int],
) -> PlaceholderEntity:
    """One placeholder with a span for each variant."""

    return PlaceholderEntity(
        id=identifier,
        kind=kind,
        number=number,
        spans=tuple(Span(start=start, end=end) for start, end in spans),
    )


def test_a_known_name_is_replaced() -> None:
    original = "Acme Ltd pays the invoice."
    entities = (entity("e1", PlaceholderKind.COMPANY, 1, (0, 8)),)
    result = replace_known_names(original, entities, original)
    assert result.text == "⟦Company 1⟧ pays the invoice."
    assert result.replacements == (
        NameReplacement(
            span=Span(start=0, end=11),
            name="Acme Ltd",
            placeholder="⟦Company 1⟧",
        ),
    )


def test_one_word_name_matches_any_case() -> None:
    entities = (entity("e1", PlaceholderKind.COMPANY, 1, (0, 4)),)
    result = replace_known_names("acme and ACME", entities, "Acme")
    assert result.text == "⟦Company 1⟧ and ⟦Company 1⟧"


def test_two_word_name_matches_whole_words_only() -> None:
    entities = (entity("e1", PlaceholderKind.COMPANY, 1, (0, 8)),)
    text = "Acme Ltdx and xAcme Ltd and Acme Ltd."
    result = replace_known_names(text, entities, "Acme Ltd")
    assert result.text == "Acme Ltdx and xAcme Ltd and ⟦Company 1⟧."


def test_a_name_inside_a_longer_word_is_left() -> None:
    entities = (entity("e1", PlaceholderKind.PERSON, 1, (0, 3)),)
    result = replace_known_names("Annual plan", entities, "Ann")
    assert result.text == "Annual plan"
    assert result.replacements == ()


def test_longer_name_wins() -> None:
    original = "Ann and Ann Marie"
    entities = (
        entity("e1", PlaceholderKind.PERSON, 1, (0, 3)),
        entity("e2", PlaceholderKind.PERSON, 2, (8, 17)),
    )
    result = replace_known_names(original, entities, original)
    assert result.text == "⟦Person 1⟧ and ⟦Person 2⟧"
    assert [replacement.name for replacement in result.replacements] == ["Ann", "Ann Marie"]


def test_every_variant_of_one_entity_maps_to_one_placeholder() -> None:
    original = "Acme Ltd and Acme"
    entities = (entity("e1", PlaceholderKind.COMPANY, 1, (0, 8), (13, 17)),)
    result = replace_known_names(original, entities, original)
    assert result.text == "⟦Company 1⟧ and ⟦Company 1⟧"
    assert [replacement.placeholder for replacement in result.replacements] == [
        "⟦Company 1⟧",
        "⟦Company 1⟧",
    ]


def test_marker_characters_in_the_text_are_escaped() -> None:
    result = replace_known_names("a ⟦ b", (), "a ⟦ b")
    assert result.text == "a [ b"


def test_replacements_list_every_change_with_its_span() -> None:
    entities = (entity("e1", PlaceholderKind.COMPANY, 1, (0, 4)),)
    result = replace_known_names("Acme pays Acme", entities, "Acme")
    assert result.text == "⟦Company 1⟧ pays ⟦Company 1⟧"
    assert [replacement.span for replacement in result.replacements] == [
        Span(start=0, end=11),
        Span(start=17, end=28),
    ]
    assert [replacement.name for replacement in result.replacements] == ["Acme", "Acme"]


def test_restored_text_is_not_replaced_twice() -> None:
    original = "Acme Ltd pays."
    entities = (entity("e1", PlaceholderKind.COMPANY, 1, (0, 8)),)
    first = replace_known_names(original, entities, original)
    second = replace_known_names(first.text, entities, original)
    assert second.text == first.text
    assert second.replacements == ()


def test_an_empty_entity_list_changes_nothing() -> None:
    text = "Nothing to hide here."
    result = replace_known_names(text, (), text)
    assert result.text == text
    assert result.replacements == ()
