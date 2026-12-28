"""The parties of the opening lines (S12D-M4-T9; Spec 3 step 5, 4.2 and 5)."""

import re
from pathlib import Path

import pytest

from clause_tracer.core import DefinedTerm, Span
from clause_tracer.privacy import OpeningParty, find_opening_parties

SAMPLES = Path(__file__).resolve().parents[2] / "ingest" / "samples"
AGENCY = OpeningParty(
    name="Brightline Studio Ltd",
    address="14 Harbour Street, Leeds LS1 4AB",
    role="the Agency",
)
DEVELOPER = OpeningParty(
    name="Karim Benali",
    address="27 Rue Didouche Mourad, Algiers 16000, Algeria",
    role="the Developer",
)
FIRST = (
    "Brightline Studio Ltd, a company registered in England and Wales, whose registered "
    'office is at 14 Harbour Street, Leeds LS1 4AB ("the Agency")'
)
SECOND = 'Karim Benali of 27 Rue Didouche Mourad, Algiers 16000, Algeria ("the Developer")'
CLAUSES = "\n1. Definitions\n1.1 In this Agreement these words have these meanings."


def _find(text: str, *hidden: str) -> tuple[OpeningParty, ...]:
    """Read a text whose quoted words are all defined terms."""
    terms = [
        DefinedTerm(term=term, definition=Span(start=0, end=1), uses=())
        for term in re.findall(r"[\"“‘](?:the )?([^\"“”‘’]+)[\"”’]", text)
    ]
    left_out = [
        Span(start=text.index(words), end=text.index(words) + len(words)) for words in hidden
    ]
    return find_opening_parties(text, left_out, terms)


def _pair(first: str, second: str = SECOND) -> tuple[OpeningParty, ...]:
    return _find(f"Agreement\nParties\n(1) {first}.\n(2) {second}.{CLAUSES}")


def test_the_sample_contract() -> None:
    text = (SAMPLES / "developer-agreement.txt").read_text(encoding="utf-8")

    assert _find(text) == (AGENCY, DEVELOPER)


@pytest.mark.parametrize(
    "opening",
    [
        f"This Agreement is made between {FIRST} and {SECOND}.",
        f"THIS AGREEMENT is made on 5 November 2026\nBETWEEN:\n(1) {FIRST}; and\n(2) {SECOND}.",
        f"This Agreement is by and between {FIRST}, and {SECOND} (each a party).",
        f"Agreement between Brightline and Karim\nMade between {FIRST} and {SECOND}.",
        f"Parties: (1) {FIRST}; and\n(2) {SECOND}",
        f"PARTIES\n\n1. {FIRST}\n\n2. {SECOND}\n",
        f"The Parties\n(a) {FIRST},\n(b) {SECOND}.\nBackground\n(A) The Agency designs sites.",
        f"Parties\n(1) {FIRST}.\n(2) {SECOND}.".replace(" Harbour", "\nHarbour"),
    ],
    ids=["between", "BETWEEN", "by and", "title", "one line", "1.", "(a)", "a wrapped line"],
)
def test_the_forms_that_are_read(opening: str) -> None:
    assert _find(opening + CLAUSES) == (AGENCY, DEVELOPER)


def test_three_parties() -> None:
    third = 'Sarah Jones of 3 Mill Lane, York YO1 7AA ("the Guarantor")'
    sarah = OpeningParty(
        name="Sarah Jones", address="3 Mill Lane, York YO1 7AA", role="the Guarantor"
    )
    block = f"Parties\n(1) {FIRST}.\n(2) {SECOND}.\n(3) {third}."
    between = f"Made between {FIRST}, {SECOND} and {third}."

    assert _find(block + CLAUSES) == (AGENCY, DEVELOPER, sarah)
    assert _find(between + CLAUSES) == (AGENCY, DEVELOPER, sarah)


@pytest.mark.parametrize(
    "first",
    [
        '[Name] of 14 Harbour Street, Leeds ("the Agency")',
        '____________ of 14 Harbour Street, Leeds ("the Agency")',
        'Company Name of 14 Harbour Street, Leeds ("the Agency")',
        '[Company] Ltd ("the Agency")',
        '……… ("the Agency")',
    ],
)
def test_a_blank_is_not_a_name(first: str) -> None:
    assert _pair(first) == ()


@pytest.mark.parametrize(
    "first",
    [
        "Brightline Studio Ltd of 14 Harbour Street, Leeds",
        'the owner of the studio ("the Agency")',
        'University of Leeds, 14 Harbour Street ("the Agency")',
        'Jane Smith of Leeds ("the Agency")',
        'John Smith and Jane Smith ("the Agency")',
        'Brightline Studio Ltd, a company, and Jane Smith ("the Agency")',
        'Brightline Studio Ltd and Jane Smith (together "the Agency")',
        'Brightline Studio Ltd trading as Bright ("the Agency")',
        'Smith, Jones ("the Agency")',
        'Karim Benali ("the Agency")',
        'Brightline Studio Ltd ("the Developer")',
    ],
)
def test_one_party_that_is_not_sure_gives_none(first: str) -> None:
    assert _pair(first) == ()


def test_an_entry_that_was_not_reached_gives_none() -> None:
    text = f"Parties\n(1) {FIRST}.\n(2) {SECOND}.\nand also\n(3) the guarantor."

    assert _find(text + CLAUSES) == ()


def test_the_clauses_after_a_block_with_plain_numbers_are_not_entries() -> None:
    text = f"Parties\n1. {FIRST}\n2. {SECOND}\n1. Definitions\n2. Term\n3. The Services"

    assert _find(text) == (AGENCY, DEVELOPER)


def test_no_party_opening() -> None:
    text = (
        "Terms of service\nThe agreement between the Agency and its customer stays in force."
        + CLAUSES
        + f"\n2. This clause is made between {FIRST} and {SECOND}."
    )

    assert _find(text) == ()
    assert _find("") == ()


def test_a_role_that_is_not_a_defined_term_gives_none() -> None:
    text = f"Parties\n(1) {FIRST}.\n(2) {SECOND}." + CLAUSES

    assert find_opening_parties(text, [], []) == ()


def test_a_party_in_hidden_text_is_not_read() -> None:
    planted = '(3) Planted Holdings Ltd of 1 Trap Street, Leeds ("the Payee").'
    text = f"Parties\n(1) {FIRST}.\n(2) {SECOND}.\n{planted}{CLAUSES}"

    assert len(_find(text)) == 3
    assert _find(text, planted) == (AGENCY, DEVELOPER)


def test_hidden_letters_inside_a_name_give_none() -> None:
    text = f"Parties\n(1) {FIRST}.\n(2) {SECOND}.{CLAUSES}".replace("Karim", "KariXYm")

    assert _find(text, "XY") == ()


def test_only_hidden_parties_give_none() -> None:
    text = f"Agreement\nParties\n(1) {FIRST}.\n(2) {SECOND}.{CLAUSES}"

    assert _find(text, f"(1) {FIRST}.", f"(2) {SECOND}.") == ()


@pytest.mark.parametrize(
    ("words", "address"),
    [
        (" of 14 Harbour Street, Leeds LS1 4AB", "14 Harbour Street, Leeds LS1 4AB"),
        (" of Flat 3, The Mill, Leeds, England", "Flat 3, The Mill, Leeds, England"),
        (", with its address at 5 Mill Lane, York, England", "5 Mill Lane, York, England"),
        (
            ", whose registered office is at 5 Mill Lane, York, a company registered in England",
            "5 Mill Lane, York",
        ),
        (
            " (company number 09876543) whose registered office is at The Mill, 5 Mill Lane, York",
            "The Mill, 5 Mill Lane, York",
        ),
        ("", None),
        (", 14 Harbour Street, Leeds", None),
        (", whose registered office is at The Mill, York", None),
        (", whose registered office is at [address] 5", None),
        (", a company registered in England with number 09876543", None),
        (", whose email address is studio1@brightline.example", None),
    ],
)
def test_the_address_needs_clear_words_and_a_digit(words: str, address: str | None) -> None:
    found = _pair(f'Brightline Studio Ltd{words} ("the Agency")')

    assert [party.name for party in found] == ["Brightline Studio Ltd", "Karim Benali"]
    assert found[0].address == address


def test_an_initial_is_not_a_number_of_an_entry() -> None:
    found = _find(f'Made between A. Smith ("the Agency") and {SECOND}.' + CLAUSES)

    assert [party.name for party in found] == ["A. Smith", "Karim Benali"]


@pytest.mark.parametrize(
    "name",
    ["Acme, Inc.", "Acme (UK) Ltd", "Marie de la Tour", "Studio 54 Ltd", "Smith & Jones LLP"]
    + ["Zoé Lefèvre", "Zoe\u0301 Lefe\u0300vre", "O'Neill-Hart Design"],
)
def test_names_are_kept_as_the_contract_writes_them(name: str) -> None:
    found = _pair(f'{name}, a business (the "Agency")')

    assert [party.name for party in found] == [name, "Karim Benali"]
    assert found[0].role == "Agency"
