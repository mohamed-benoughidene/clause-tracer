"""Words that the contract already sends are not hidden again (S12D-M4-T5, point 1)."""

from clause_tracer.cli.names import hide_names
from clause_tracer.cli.rewrite_gate import GateClear, GateNeedsConfirmation, gate_text
from clause_tracer.core import (
    FakePiiDetector,
    PiiSource,
    PiiSuggestion,
    PlaceholderEntity,
    PlaceholderKind,
    SentTextRecord,
    Span,
)
from clause_tracer.ingest import read_pasted_text
from clause_tracer.privacy import anonymise

LONG = "Development Services Agreement"
# The short form "Agreement" is a second spelling of company 1; the words
# "This Agreement" stay in the contract text, because they are not a name span.
CONTRACT = (
    f"{LONG} (the Agreement). This Agreement is dated 1 May. "
    "The file paid-test-agreement.txt holds the terms.\n"
)


def _span_of(text: str, name: str, start_at: int = 0) -> Span:
    start = text.index(name, start_at)
    return Span(start=start, end=start + len(name))


def _outputs(
    entities: tuple[PlaceholderEntity, ...],
    contract: str = CONTRACT,
    sent: str | None = None,
) -> dict[str, object]:
    """The step outputs of one contract; `sent` stands for a sent text with a part left out."""

    document = read_pasted_text(contract)
    placeholder = anonymise(document, entities)
    text = placeholder.text if sent is None else sent
    record = SentTextRecord(
        text=text,
        to_placeholder=tuple(range(len(text))),
        to_placeholder_end=tuple(range(1, len(text) + 1)),
    )
    return {"read": document, "anonymise": placeholder, "sent_text": record}


def _agreement_outputs() -> dict[str, object]:
    long_span = _span_of(CONTRACT, LONG)
    short_span = _span_of(CONTRACT, "Agreement", start_at=long_span.end)
    entity = PlaceholderEntity(
        id="e1",
        kind=PlaceholderKind.COMPANY,
        number=1,
        spans=(long_span, short_span),
    )
    return _outputs((entity,))


def test_the_long_company_name_is_still_replaced() -> None:
    hide = hide_names(_agreement_outputs())
    assert hide(f"Pay under {LONG}.") == "Pay under ⟦Company 1⟧."


def test_a_short_form_the_contract_still_sends_stays_as_typed() -> None:
    hide = hide_names(_agreement_outputs())
    assert hide("Read under this Agreement.") == "Read under this Agreement."


def test_a_file_name_with_the_short_form_stays_as_typed() -> None:
    hide = hide_names(_agreement_outputs())
    assert hide("See paid-test-agreement.txt.") == "See paid-test-agreement.txt."


def test_a_lower_case_short_form_follows_its_name() -> None:
    hide = hide_names(_agreement_outputs())
    assert hide("Read the agreement.") == "Read the agreement."


def test_a_company_short_name_hidden_everywhere_is_still_replaced() -> None:
    contract = "Acme Ltd signs. Acme pays.\n"
    first = _span_of(contract, "Acme Ltd")
    second = _span_of(contract, "Acme", start_at=first.end)
    entity = PlaceholderEntity(
        id="e1", kind=PlaceholderKind.COMPANY, number=1, spans=(first, second)
    )
    outputs = _outputs((entity,), contract)
    assert hide_names(outputs)("Acme must pay.") == "⟦Company 1⟧ must pay."


def test_a_person_with_a_common_word_as_name_is_still_replaced() -> None:
    contract = "Will Smith signs. They will sign too.\n"
    span = _span_of(contract, "Will Smith")
    entity = PlaceholderEntity(id="p1", kind=PlaceholderKind.PERSON, number=1, spans=(span,))
    outputs = _outputs((entity,), contract)
    assert hide_names(outputs)("Will Smith pays.") == "⟦Person 1⟧ pays."


def test_a_company_word_the_contract_sends_is_not_asked_about_in_the_gate() -> None:
    contract = "The Agency shall pay the fee.\n"
    outputs = _outputs((), contract)
    text = "The Agency will sign."
    start = text.index("Agency")
    found = PiiSuggestion(
        span=Span(start=start, end=start + len("Agency")),
        kind=PlaceholderKind.COMPANY,
        source=PiiSource.NER,
    )
    result = gate_text(
        text=text,
        outputs=outputs,
        parties=(),
        detector=FakePiiDetector({text: (found,)}),
    )
    assert result == GateClear(text=text)


def test_a_company_word_the_contract_does_not_send_is_asked_about() -> None:
    contract = "The fee is due.\n"
    outputs = _outputs((), contract)
    text = "The Agency will sign."
    start = text.index("Agency")
    found = PiiSuggestion(
        span=Span(start=start, end=start + len("Agency")),
        kind=PlaceholderKind.COMPANY,
        source=PiiSource.NER,
    )
    result = gate_text(
        text=text,
        outputs=outputs,
        parties=(),
        detector=FakePiiDetector({text: (found,)}),
    )
    assert isinstance(result, GateNeedsConfirmation)
    assert result.texts == ("Agency",)


def test_a_person_word_the_contract_sends_is_still_asked_about() -> None:
    contract = "Will shows the terms. The fee is due.\n"
    outputs = _outputs((), contract)
    text = "Will needs to sign."
    found = PiiSuggestion(
        span=Span(start=0, end=len("Will")),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    result = gate_text(
        text=text,
        outputs=outputs,
        parties=(),
        detector=FakePiiDetector({text: (found,)}),
    )
    assert isinstance(result, GateNeedsConfirmation)
    assert result.texts == ("Will",)


def test_a_company_name_that_stands_only_in_an_unsent_part_stays_hidden() -> None:
    contract = "Acme Ltd signs.\nAcme Ltd draft, white text.\n"
    entity = PlaceholderEntity(
        id="e1",
        kind=PlaceholderKind.COMPANY,
        number=1,
        spans=(_span_of(contract, "Acme Ltd"),),
    )
    outputs = _outputs((entity,), contract, sent="⟦Company 1⟧ signs.\n")
    assert hide_names(outputs)("Acme Ltd pays.") == "⟦Company 1⟧ pays."
