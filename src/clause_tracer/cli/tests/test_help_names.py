"""The known-name callable leaves the help texts and the role text unchanged (S10B-M2-T2).

The outputs are built as the steps build them for the sample contract: the
read step, the anonymise function and the sent text step. The two party names
of the sample are the known names, so the callable really does replace text.
The role text uses words such as "developer" and "client", which must stay.
"""

import tomllib
from pathlib import Path
from typing import cast

import clause_tracer.ingest
from clause_tracer.checking.prompt_rules import PARTY_SENTENCE, ROLE_TEXT
from clause_tracer.cli.names import hide_names
from clause_tracer.cli.pipeline import STARTER_HELP, read_step, sent_text_step
from clause_tracer.cli.steps import StepCall
from clause_tracer.core import (
    Document,
    PlaceholderEntity,
    PlaceholderKind,
    PlaceholderText,
    RawKind,
    ReviewId,
    SentTextRecord,
    Span,
)
from clause_tracer.ingest import read_file
from clause_tracer.privacy import anonymise

SAMPLE = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
COMPANY = "Brightline Studio Ltd"
PERSON = "Karim Benali"


def _never() -> bool:
    return False


def _sample_outputs() -> dict[str, object]:
    data = SAMPLE.read_bytes()
    read = read_step(source_name=SAMPLE.name, reader=read_file)
    document = read.run(
        StepCall(
            review_id=ReviewId("sample"),
            raw={RawKind.SOURCE_FILE: (data,)},
            outputs={},
            ai=None,
            cancel=_never,
        )
    )
    assert isinstance(document, Document)
    entities = tuple(
        PlaceholderEntity(
            id=f"e{number}",
            kind=kind,
            number=number,
            spans=(_span(document.text, name),),
        )
        for number, (kind, name) in enumerate(
            ((PlaceholderKind.COMPANY, COMPANY), (PlaceholderKind.PERSON, PERSON)), start=1
        )
    )
    placeholder = anonymise(document, entities)
    assert isinstance(placeholder, PlaceholderText)
    outputs: dict[str, object] = {"read": document, "anonymise": placeholder}
    sent = sent_text_step().run(
        StepCall(
            review_id=ReviewId("sample"),
            raw={},
            outputs=outputs,
            ai=None,
            cancel=_never,
        )
    )
    assert isinstance(sent, SentTextRecord)
    outputs["sent_text"] = sent
    return outputs


def _span(text: str, name: str) -> Span:
    start = text.index(name)
    return Span(start=start, end=start + len(name))


def _help_texts() -> list[str]:
    data = tomllib.loads(STARTER_HELP.read_text(encoding="utf-8"))
    return list(cast(dict[str, str], data["help"]).values())


def test_the_callable_really_hides_the_sample_names() -> None:
    hide = hide_names(_sample_outputs())
    assert hide(PERSON) != PERSON
    # A company name that the sent text still holds stays (S12D-M4-T5).
    assert hide(COMPANY) == COMPANY


def test_the_ten_help_texts_are_unchanged() -> None:
    hide = hide_names(_sample_outputs())
    texts = _help_texts()
    assert len(texts) == 10
    for text in texts:
        assert hide(text) == text


def test_the_role_text_and_its_party_sentence_are_unchanged() -> None:
    hide = hide_names(_sample_outputs())
    assert hide(ROLE_TEXT) == ROLE_TEXT
    assert hide(PARTY_SENTENCE) == PARTY_SENTENCE
