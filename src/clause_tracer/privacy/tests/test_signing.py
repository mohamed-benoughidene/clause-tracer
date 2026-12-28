"""The person to write to for a party, from the signature lines (S12D-M4-T7; Spec 5)."""

from pathlib import Path

import pytest

from clause_tracer.core import Span
from clause_tracer.privacy import find_contact

SAMPLES = Path(__file__).resolve().parents[2] / "ingest" / "samples"
COMPANY = "Brightline Studio Ltd"
PERSON = "Karim Benali"
SIGNED = f"Signed for and on behalf of {COMPANY} by Sarah Jones, Director"


def _find(text: str, party: str = COMPANY, *hidden: str) -> str | None:
    text = "14.6 The last clause.\n\n" + text + "\n"
    left_out = [
        Span(start=text.index(words), end=text.index(words) + len(words)) for words in hidden
    ]
    return find_contact(text, left_out, party)


def test_the_sample_contract() -> None:
    text = (SAMPLES / "developer-agreement.txt").read_text(encoding="utf-8")

    assert find_contact(text, [], COMPANY) == "Sarah Jones, Brightline Studio Ltd"
    assert find_contact(text, [], PERSON) == "Karim Benali"


@pytest.mark.parametrize(
    "line",
    [
        SIGNED,
        f"SIGNED for and on behalf of {COMPANY} by Sarah Jones",
        f"Signed on behalf of {COMPANY} by: Sarah Jones, Director",
        f"Executed as a deed for and on behalf of {COMPANY} by Sarah Jones, Director",
        f"Signed for and on behalf of {COMPANY} (the Agency) by Ms Sarah Jones, Director",
        "Signed for and on behalf of Brightline Studio Limited by Sarah Jones, Director",
        f"Signed for and on behalf of\n{COMPANY}\nby Sarah Jones, Director",
        f"Signed for and on behalf of {COMPANY} by Sarah Jones\nDirector\n\nDate:",
        f"Signed by Sarah Jones, Director, for and on behalf of {COMPANY}",
        f"Signed by Sarah Jones for and on behalf of {COMPANY}",
        f"{SIGNED}\n\nSchedule 1\n\n{SIGNED}",
        f"Signed for and on behalf of {COMPANY} by Sarah Jones in the presence of Tom Hill",
    ],
)
def test_the_signer_of_a_company(line: str) -> None:
    assert _find(line) == "Sarah Jones, Brightline Studio Ltd"


@pytest.mark.parametrize(
    "line",
    [
        "",
        "Signed by Karim Benali",
        "Signed for and on behalf of Northgate Media Ltd by Sarah Jones, Director",
        f"Signed for and on behalf of {COMPANY}: ____________",
        f"Signed for and on behalf of {COMPANY} by ____________",
        f"Signed for and on behalf of {COMPANY} by [Name], Director",
        f"Signed for and on behalf of {COMPANY} by its Director",
        f"Signed for and on behalf of {COMPANY} by Sarah",
        f"Signed for and on behalf of {COMPANY} by S. Jones, Director",
        f"Signed for and on behalf of {COMPANY} by Mr Jones, Director",
        f"Signed for and on behalf of {COMPANY} by SARAH JONES, Director",
        f"Signed for and on behalf of {COMPANY} by Managing Director",
        f"Signed for and on behalf of {COMPANY} by Northgate Services Ltd, Director",
        f"Signed for and on behalf of {COMPANY} by Sarah Jones and Tom Hill",
        f"Signed for and on behalf of {COMPANY} by Sarah Jones, Director, and Tom Hill, Secretary",
        f"Signed for and on behalf of {COMPANY} by Sarah Jones, Tom Hill",
        f"Signed for and on behalf of {COMPANY} by Mary Ann\nJones, Director",
        f"{SIGNED}\nSigned for and on behalf of {COMPANY} by Tom Hill, Secretary",
        f"{SIGNED}\nSigned for and on behalf of {COMPANY} by ____________",
        f"The Agency shall ensure that notices on behalf of {COMPANY} by Sarah Jones are sent.",
    ],
)
def test_a_company_with_no_sure_signer_gives_nothing(line: str) -> None:
    assert _find(line) is None


@pytest.mark.parametrize(
    "line",
    [
        "Signed by Karim Benali",
        "SIGNED by Karim Benali\nDate: ________",
        "Signed by Mr Karim Benali.",
        "Executed as a deed by Karim Benali",
        "Signed by Karim Benali in the presence of Tom Hill",
    ],
)
def test_a_person_who_signs_alone(line: str) -> None:
    assert _find(line, PERSON) == "Karim Benali"


def test_a_title_shows_that_the_party_is_a_person() -> None:
    assert _find("", "Mr Karim Benali") == "Karim Benali"


@pytest.mark.parametrize(
    ("line", "party"),
    [
        ("", PERSON),
        ("Signed by the Developer", PERSON),
        (f"Signed by {PERSON} for and on behalf of Northgate Media Ltd", PERSON),
        (f"Signed by {PERSON}, Director\nfor and on behalf of Northgate Media Ltd", PERSON),
        ("Signed by Brightline Studio", "Brightline Studio"),
        ("Signed by Leeds City Council", "Leeds City Council"),
        ("Signed by University of Leeds", "University of Leeds"),
        ("Signed by Brightline", "Brightline"),
        ("Kestrel Hart, a partnership of two designers.\nSigned by Kestrel Hart", "Kestrel Hart"),
        ("Signed by Dr Benali", "Dr Benali"),
    ],
)
def test_a_party_of_an_unknown_kind_gives_nothing(line: str, party: str) -> None:
    assert _find(line, party) is None


def test_hidden_text_is_never_read() -> None:
    assert _find(SIGNED, COMPANY, SIGNED) is None
    assert _find(SIGNED, COMPANY, "Sarah Jones") is None
    assert _find("Signed by Karim Benali", PERSON, "Signed by Karim Benali") is None


def test_a_hidden_second_signer_does_not_count() -> None:
    other = f"Signed for and on behalf of {COMPANY} by Tom Hill, Secretary"

    assert _find(f"{SIGNED}\n{other}", COMPANY, other) == "Sarah Jones, Brightline Studio Ltd"
