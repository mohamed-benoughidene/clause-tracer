"""Every stored text field is a Wording or is on the owner's allow-list (ADR 0016, S6-M1-T16).

`plain_text_fields` finds the fields of a shape whose type holds `str`. A
`NewType` id and a `Wording` field do not hold `str` by this rule, so the
files that carry wording keep their written-by value. The allow-list names
every other text field and why it is not wording.
"""

import dataclasses
from collections.abc import Iterable
from typing import get_args, get_type_hints

import clause_tracer.core
from clause_tracer.core import Wording

PLAIN_TEXT_FIELDS: frozenset[str] = frozenset(
    {
        # Ids, codes, hashes and names of steps, prompts and schemas.
        "AiRecord.step",
        "CallInputs.call_key",
        "AiRecord.request_sha256",
        "AiRecord.error_code",
        "AiRequest.step",
        "AiRequest.prompt_id",
        "AiRequest.schema_id",
        "AiReply.generation_id",
        "CallFailed.code",
        "InputWarning.code",
        "PlaceholderEntity.id",
        "Segment.entity_id",
        "SourceFile.sha256",
        "DerivedRecord.step",
        "DerivedRecord.cache_key",
        "DetectorFindings.text_sha256",
        "DetectorFindings.detector_name",
        "NotCoveredClause.clause_type",
        "Clause.numbering_source",
        "SideText.ref",
        # Models, providers and settings.
        "AiRequest.model",
        "AiReply.model_used",
        "AiReply.provider_used",
        "Settings.default_model",
        "Settings.step_models",
        "Settings.data_dir",
        "Settings.log_level",
        "Settings.theme",
        # The AI's raw reply and the prompt, kept exactly (D8).
        "AiReply.text",
        "PromptMessage.role",
        "PromptMessage.text",
        "AiRequest.json_schema",
        # Contract text, or text read from the contract file.
        "Document.text",
        "PlaceholderText.text",
        "SentTextRecord.text",
        "QuoteFold.text",
        "MatchKey.text",
        "Clause.number",
        "Clause.heading",
        "DefinedTerm.term",
        "OutsideDocument.name",
        "WarningRead.name",  # the name of an outside document
        "SideText.text",
        "SideText.author",
        "TrackedChange.earlier",
        "TrackedChange.new",
        "TrackedChange.author",
        "LookAlike.characters",  # single suspect characters from the contract, not wording
        "CheckedValue.raw_value",
        "CheckedValue.unit_as_written",
        "CheckedValue.start_point_as_written",
        "GoverningLaw.place",
        "ValueVerdict.readable_value",
        "NothingFound.searches",
        "SourceFile.name",
        # Inputs of the output scans, never stored.
        "ScanContext.known_placeholders",
        "ScanContext.defined_roles",
        "ScanContext.clause_numbers",
        "ScanContext.quote",
        "ScanContext.source_text",
        # Playbook text, which carries no written-by value (ADR 0005, 13 Nov 2026).
        "Playbook.name",
        "Playbook.side",
        "Position.topic",
        "Position.why_note",
        "WordsRule.preferred",
        "WordsRule.acceptable",
        "WordsRule.walk_away",
        "YesNoRule.question",
        # Names the user typed, or a file name.
        "Customer.name",
        "Party.name",
        "Party.address",
        "ReviewRow.name",
        "PrivacyCorrection.texts",
        "MessageState.to_name",
        "MessageState.from_name",
        # Item keys and a hash of labels, kept by the message state.
        "MessageState.ticked",
        "MessageState.labels_digest",
        # The wording itself.
        "Wording.text",
        # A panel sentence, with its written_by field beside it (ADR 0016).
        "PanelText.text",
        # The text of a report, built for one output and never stored.
        "ReportItem.topic",
        "ReportItem.clause_number",
        "ReportItem.quote",
        "ReportItem.condition",
        "ReportItem.why",
        "ReportMissing.topic",
        "ReportMissing.why",
        "ReportNotCovered.clause_type",
        "ReportSuggestion.clause_number",
        "ReportSuggestion.topic",
        "ReportInput.review_name",
        "ReportInput.playbook_name",
        "FullReportInput.contract_text",
    }
)


def _holds_str(shape_type: object) -> bool:
    if shape_type is str:
        return True
    return any(_holds_str(argument) for argument in get_args(shape_type))


def plain_text_fields(shapes: Iterable[type]) -> frozenset[str]:
    """Return "Shape.field" for every field whose type holds `str`."""

    found: set[str] = set()
    for shape in shapes:
        if not dataclasses.is_dataclass(shape):
            continue
        hints = get_type_hints(shape)
        for field in dataclasses.fields(shape):
            if _holds_str(hints[field.name]):
                found.add(f"{shape.__name__}.{field.name}")
    return frozenset(found)


def _exported_dataclasses() -> list[type]:
    shapes: list[type] = []
    for name in clause_tracer.core.__all__:
        obj = getattr(clause_tracer.core, name)
        if isinstance(obj, type) and dataclasses.is_dataclass(obj):
            shapes.append(obj)
    return shapes


def test_every_text_field_is_wording_or_listed() -> None:
    # Promise test: every stored text keeps a written-by value (schema part).
    assert plain_text_fields(_exported_dataclasses()) == PLAIN_TEXT_FIELDS


def test_helper_flags_a_plain_note() -> None:
    @dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
    class _NoteShape:
        note: str | None

    assert plain_text_fields((_NoteShape,)) == frozenset({"_NoteShape.note"})


def test_helper_passes_a_wording_note() -> None:
    @dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
    class _WordingShape:
        note: Wording | None

    assert plain_text_fields((_WordingShape,)) == frozenset()


def test_helper_reads_inside_tuples() -> None:
    @dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
    class _TupleShape:
        notes: tuple[str, ...]

    assert plain_text_fields((_TupleShape,)) == frozenset({"_TupleShape.notes"})
