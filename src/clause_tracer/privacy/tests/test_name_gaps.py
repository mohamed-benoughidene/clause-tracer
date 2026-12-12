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


# S9-M2-T3: typed party names.
@pytest.mark.parametrize(
    "name",
    [
        "Beta Gadgets Corporation",
        "Beta Gadgets Incorporated",
        "Beta Gadgets LP",
        "Beta Gadgets SRL",
        "Beta Gadgets L.L.C.",
        "Beta Gadgets S.A.",
        "Beta Gadgets GmbH & Co. KG",
        "Beta Gadgets， Ltd",
    ],
)
def test_a_typed_company_is_hidden_without_its_ending(name: str) -> None:
    assert sent("Beta Gadgets delivers.", name) == "⟦Company 1⟧ delivers."


@pytest.mark.parametrize("name", ["Beta (UK) Ltd", "Beta Co., Ltd."])
def test_a_typed_company_is_hidden_by_its_bare_name(name: str) -> None:
    assert sent("Beta delivers.", name) == "⟦Company 1⟧ delivers."


@pytest.mark.parametrize("name", ["Sarah Jones,", "Sarah Jones，"])
def test_a_comma_at_the_end_of_a_typed_name_is_ignored(name: str) -> None:
    assert sent("Sarah Jones signs.", name) == "⟦Person 1⟧ signs."


# S9-M2-T4: the short name of a found company.
def test_a_found_company_loses_all_its_endings() -> None:
    assert "Acme" not in sent("Acme GmbH & Co. KG signs. Acme delivers.")


# S9-M2-T5: the company rule.
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param(
            "Acme Widgets, INC. signs. Acme Widgets delivers.",
            "⟦Company 1⟧. signs. ⟦Company 1⟧ delivers.",
            id="capital_inc",
        ),
        pytest.param(
            "ACME WIDGETS, LTD signs. Acme Widgets delivers.",
            "⟦Company 1⟧ signs. ⟦Company 1⟧ delivers.",
            id="capital_ltd",
        ),
        pytest.param(
            "ACME WIDGETS CORPORATION signs. Acme Widgets delivers.",
            "⟦Company 1⟧ signs. ⟦Company 1⟧ delivers.",
            id="capital_corporation",
        ),
        pytest.param(
            "ACME WIDGETS LIMITED signs. Acme Widgets delivers.",
            "⟦Company 1⟧ signs. ⟦Company 1⟧ delivers.",
            id="capital_limited",
        ),
        pytest.param(
            "BY AND BETWEEN ACME WIDGETS, INC. Acme Widgets delivers.",
            "BY AND BETWEEN ⟦Company 1⟧. ⟦Company 1⟧ delivers.",
            id="capital_lead_words",
        ),
        pytest.param(
            "Acme Widgets (UK) Ltd signs. Acme Widgets delivers.",
            "⟦Company 1⟧ signs. ⟦Company 1⟧ delivers.",
            id="bracket_ltd",
        ),
        pytest.param(
            "Acme Widgets (Holdings) Limited signs. Acme Widgets delivers.",
            "⟦Company 1⟧ signs. ⟦Company 1⟧ delivers.",
            id="bracket_limited",
        ),
        pytest.param(
            "Acme Widgets (Shanghai) Co., Ltd. signs. Acme Widgets delivers.",
            "⟦Company 1⟧. signs. ⟦Company 1⟧ delivers.",
            id="bracket_co_ltd",
        ),
        pytest.param(
            "Acme Widgets Co Ltd signs. Acme Widgets delivers.",
            "⟦Company 1⟧ signs. ⟦Company 1⟧ delivers.",
            id="co_ltd",
        ),
        pytest.param(
            "Acme Widgets， Ltd signs. Acme Widgets delivers.",
            "⟦Company 1⟧ signs. ⟦Company 1⟧ delivers.",
            id="full_width_comma",
        ),
        pytest.param(
            "Fee\tAcme Widgets Ltd. Acme Widgets delivers.",
            "⟦Company 1⟧. ⟦Company 1⟧ delivers.",
            id="after_a_tab",
        ),
    ],
)
def test_the_rule_hides_the_company_and_its_short_name(text: str, expected: str) -> None:
    assert sent(text) == expected


# Guards: these pass before and after S9-M2-T5.
@pytest.mark.parametrize(
    "text",
    [
        "IN NO EVENT SHALL LIABILITY BE LIMITED.",
        "THE SERVICES ARE LIMITED TO THE FEES.",
        "THE TERMS ARE INCORPORATED HEREIN.",
    ],
)
def test_capital_clause_words_are_not_a_company(text: str) -> None:
    assert sent(text) == text
