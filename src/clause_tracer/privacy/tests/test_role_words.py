"""The role words that the privacy step never hides (S10-M8-T11)."""

from clause_tracer.core import (
    FakePiiDetector,
    Party,
    PiiSource,
    PiiSuggestion,
    PlaceholderKind,
    Span,
)
from clause_tracer.privacy.finding import find_personal_data
from clause_tracer.privacy.resolve import normalised_text
from clause_tracer.privacy.role_words import release_role_words
from clause_tracer.privacy.tests.case_builder import make_case, span_of, suggestion

PERSON = PlaceholderKind.PERSON
COMPANY = PlaceholderKind.COMPANY
NER = PiiSource.NER
RULE = PiiSource.RULE
PARTY_DETAILS = PiiSource.PARTY_DETAILS
USER = PiiSource.USER


def _texts(text: str, suggestions: tuple[PiiSuggestion, ...]) -> list[str]:
    return [text[item.span.start : item.span.end] for item in suggestions]


def test_a_role_word_from_the_detector_is_released() -> None:
    text = "The customer pays."
    planted = (suggestion(text, "customer", PERSON, NER),)

    assert release_role_words(planted, text, (), frozenset()) == ()


def test_a_role_word_from_a_code_finder_is_released() -> None:
    text = "The parties agree."
    planted = (suggestion(text, "parties", PERSON, RULE),)

    assert release_role_words(planted, text, (), frozenset()) == ()


def test_the_and_the_possessive_are_folded() -> None:
    text = "the Customer pays. Customer's duty."
    planted = (
        suggestion(text, "the Customer", PERSON, NER),
        suggestion(text, "Customer's", PERSON, NER),
    )

    assert release_role_words(planted, text, (), frozenset()) == ()


def test_a_longer_span_is_kept() -> None:
    text = "Customer to Provider and customer materials."
    planted = (
        suggestion(text, "Customer to Provider", PERSON, NER),
        suggestion(text, "customer materials", PERSON, NER),
    )

    assert release_role_words(planted, text, (), frozenset()) == planted


def test_a_span_on_the_party_card_is_kept() -> None:
    text = "Client Solutions Ltd agrees."
    party_span = span_of(text, "Client Solutions Ltd")
    planted = (suggestion(text, "Client", COMPANY, NER),)

    assert release_role_words(planted, text, (party_span,), frozenset()) == planted


def test_a_party_details_or_user_suggestion_is_kept() -> None:
    text = "customer"
    planted = (
        suggestion(text, "customer", COMPANY, PARTY_DETAILS),
        suggestion(text, "customer", PERSON, USER),
    )

    assert release_role_words(planted, text, (), frozenset()) == planted


def test_a_side_word_is_released() -> None:
    text = "service. Acme Services Ltd."
    side_words = frozenset({"service", "provider"})
    planted = (
        suggestion(text, "service", PERSON, NER),
        suggestion(text, "Acme Services Ltd", COMPANY, NER),
    )

    assert release_role_words(planted, text, (), side_words) == (planted[1],)


def test_find_personal_data_keeps_party_names_and_drops_role_words() -> None:
    text = "The customer pays Client Solutions Ltd."
    case = make_case(
        [text],
        parties=(Party(name="Client Solutions Ltd", address=None, yours=False),),
    )
    planted = (
        suggestion(text, "customer", PERSON, NER),
        suggestion(text, "Client Solutions Ltd", COMPANY, NER),
    )

    result = find_personal_data(case, FakePiiDetector({text: planted}))

    found = _texts(text, result)
    assert "customer" not in [normalised_text(item) for item in found]
    assert "Client Solutions Ltd" in found


def test_a_word_of_a_party_name_on_the_card_is_kept() -> None:
    text = "Client Solutions Ltd agrees. Later the Client pays."
    case = make_case(
        [text],
        parties=(Party(name="Client Solutions Ltd", address=None, yours=False),),
    )
    later = text.rindex("Client")
    planted = (PiiSuggestion(span=Span(start=later, end=later + 6), kind=COMPANY, source=NER),)

    result = find_personal_data(case, FakePiiDetector({text: planted}))

    assert any(item.span.start == later for item in result)


def test_release_keeps_a_suggestion_equal_to_a_party_word() -> None:
    text = "The client pays."
    planted = (suggestion(text, "client", COMPANY, RULE),)

    kept = release_role_words(planted, text, (), frozenset(), frozenset({"client"}))

    assert kept == planted


def test_a_side_word_that_is_a_name_is_kept() -> None:
    text = "Dana signs."
    planted = (suggestion(text, "Dana", PERSON, NER),)

    kept = release_role_words(planted, text, (), frozenset({"dana"}))

    assert kept == planted


def test_a_side_word_outside_the_role_vocabulary_is_kept() -> None:
    text = "The agency signs."
    planted = (suggestion(text, "agency", COMPANY, NER),)

    kept = release_role_words(planted, text, (), frozenset({"agency"}))

    assert kept == planted


def test_a_side_word_of_a_role_word_is_released() -> None:
    text = "The service starts. Acme Services Ltd signs."
    planted = (
        suggestion(text, "service", COMPANY, NER),
        suggestion(text, "Acme Services Ltd", COMPANY, NER),
    )

    kept = release_role_words(planted, text, (), frozenset({"service", "provider"}))

    assert _texts(text, kept) == ["Acme Services Ltd"]
