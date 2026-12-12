"""Names that the finders used to miss (S9-M2). All names are invented."""

import pytest

from clause_tracer.core import FakePiiDetector, Party
from clause_tracer.privacy import anonymise, find_personal_data, group_entities
from clause_tracer.privacy.tests.case_builder import make_case


def sent(text: str, name: str | None = None) -> str:
    """The text that the AI would get, with no detector."""

    parties = () if name is None else (Party(name=name, address=None, yours=False),)
    case = make_case([text], parties=parties)
    found = find_personal_data(case, FakePiiDetector({}))
    return anonymise(case.document, group_entities(case.document, found)).text


# S9-M2-T2: look-alike letters.
@pytest.mark.parametrize(
    ("text", "name", "expected"),
    [
        pytest.param(
            "Pay Nоrthwind. Northwind agrees.",
            "Northwind Ltd",
            "Pay ⟦Company 1⟧. ⟦Company 1⟧ agrees.",
            id="in_the_text",
        ),
        pytest.param(
            "Аcme Widgets Ltd signs. Acme Widgets delivers.",
            None,
            "⟦Company 1⟧ signs. ⟦Company 1⟧ delivers.",
            id="found_by_the_rule",
        ),
        pytest.param(
            "Ask Sаrah Jones.",
            "Sarah Jones",
            "Ask ⟦Person 1⟧.",
            id="in_a_person_name",
        ),
        pytest.param("Ask Ιan Reid.", "Ian Reid", "Ask ⟦Person 1⟧.", id="greek_capital_iota"),
        pytest.param("Ask Sarah Jones.", "Sаrah Jones", "Ask ⟦Person 1⟧.", id="in_the_typed_name"),
    ],
)
def test_lookalike_letters_are_hidden(text: str, name: str | None, expected: str) -> None:
    assert sent(text, name) == expected
