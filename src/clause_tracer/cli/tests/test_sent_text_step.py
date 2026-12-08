"""The sent-text step and the known-name callable (S8-M3-T3)."""

from pathlib import Path

import clause_tracer.ingest
from clause_tracer.adapters.storage.codec import decode, encode
from clause_tracer.cli.names import hide_names
from clause_tracer.cli.pipeline import NoDetector, sent_steps, sent_text_step
from clause_tracer.cli.steps import StepCall
from clause_tracer.cli.tests.steps_for_tests import NOW, make_row, never_cancelled
from clause_tracer.core import (
    DerivedRecord,
    Document,
    FileKind,
    HiddenReason,
    HiddenText,
    InMemoryReviewStore,
    PlaceholderEntity,
    PlaceholderKind,
    RecordId,
    ReviewId,
    SentTextRecord,
    SourceFile,
    Span,
)
from clause_tracer.ingest import read_file
from clause_tracer.privacy import anonymise

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
REVIEW = ReviewId("review-1")


def _document(text: str, *, hidden: tuple[HiddenText, ...] = ()) -> Document:
    """One text document, with the given hidden findings."""

    return Document(
        schema_version=1,
        source=SourceFile(name="case.txt", kind=FileKind.TEXT, sha256="0" * 64, size=len(text)),
        text=text,
        char_map=(),
        glyphs=(),
        pages=(),
        furniture=(),
        hidden=hidden,
        undecodable=(),
        tracked_changes=(),
        warnings=(),
    )


def _call(outputs: dict[str, object]) -> StepCall:
    """One step call with the given step outputs and no AI."""

    return StepCall(
        review_id=REVIEW,
        raw={},
        outputs=outputs,
        ai=None,
        cancel=never_cancelled,
    )


def test_step_output_survives_the_store_round_trip() -> None:
    record = SentTextRecord(text="ab", to_placeholder=(0, 1), to_placeholder_end=(1, 2))
    store = InMemoryReviewStore()
    store.create_review(make_row(str(REVIEW)))
    store.save_derived(
        DerivedRecord(
            record_id=RecordId("d1"),
            schema_version=1,
            review_id=REVIEW,
            step="sent_text",
            step_version=2,
            cache_key="sent-text-key",
            output=encode(record),
            finished_at=NOW,
        )
    )
    loaded = store.load_derived(REVIEW, "sent-text-key")
    assert loaded is not None
    assert decode(loaded.output, SentTextRecord, part="sent_text") == record


def test_sample_contract_sent_text_has_no_hidden_marker() -> None:
    document = read_file(SAMPLE_CONTRACT.read_bytes(), name="developer-agreement.txt")
    placeholder = anonymise(document, ())
    record = sent_text_step().run(
        _call({"read": document, "anonymise": placeholder}),
    )
    assert isinstance(record, SentTextRecord)
    assert record.text == placeholder.text
    assert "[hidden text removed]" not in record.text


def test_hidden_text_in_a_fixture_becomes_the_marker() -> None:
    document = _document(
        "visible hidden text",
        hidden=(
            HiddenText(
                span=Span(start=8, end=14),
                reason=HiddenReason.TINY_FONT,
                boxes=(),
            ),
        ),
    )
    placeholder = anonymise(document, ())
    record = sent_text_step().run(
        _call({"read": document, "anonymise": placeholder}),
    )
    assert isinstance(record, SentTextRecord)
    assert record.text == "visible [hidden text removed] text"


def test_the_step_is_in_the_sent_steps_after_anonymise() -> None:
    steps = sent_steps(
        source_name="developer-agreement.txt",
        reader=read_file,
        detector=NoDetector(),
    )
    names = [spec.name for spec in steps]
    assert names.index("sent_text") == names.index("anonymise") + 1


def test_hide_names_changes_typed_text_only() -> None:
    document = _document("Acme Ltd is the supplier")
    entities = (
        PlaceholderEntity(
            id="e1",
            kind=PlaceholderKind.COMPANY,
            number=1,
            spans=(Span(start=0, end=8),),
        ),
    )
    placeholder = anonymise(document, entities)
    hide = hide_names({"read": document, "anonymise": placeholder})
    assert hide("Acme Ltd pays") == "⟦Company 1⟧ pays"
    assert hide("⟦Company 1⟧ pays") == "⟦Company 1⟧ pays"
    assert hide("No name here") == "No name here"
    assert document.text == "Acme Ltd is the supplier"
