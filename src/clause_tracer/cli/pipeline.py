"""The steps of a review (S6-M5-T6; O-46, O-87, O-88, O-90, Q-B8).

Every step is code-only. The `find` step is version 2 (stage 7: its input now
includes what the detector found). The other steps are version 1. A Draft runs
read, split, links, find and group; a sent review adds anonymise, which reads
the confirmed privacy list, and sent_text, which builds the text that leaves
the computer.
"""

from collections.abc import Callable, Sequence
from typing import Any

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.checking.sent_text import build_sent_text
from clause_tracer.cli.steps import StepCall, StepSpec
from clause_tracer.core import (
    Clause,
    Document,
    LinkMap,
    PiiDetector,
    PiiSuggestion,
    PlaceholderEntity,
    PlaceholderText,
    RawKind,
    ReviewCancelled,
    SentTextRecord,
    UnreadableFileError,
)
from clause_tracer.ingest import split_clauses
from clause_tracer.links import map_links
from clause_tracer.privacy import (
    PrivacyInput,
    anonymise,
    find_personal_data,
    group_entities,
)

Reader = Callable[..., Document]


class NoDetector:
    """The detector of stage 6: it finds nothing (stage 7 adds Presidio)."""

    def find(self, text: str) -> tuple[PiiSuggestion, ...]:
        """Return no suggestion."""

        return ()


def read_step(
    *,
    source_name: str,
    reader: Reader,
    already_read: Document | None = None,
) -> StepSpec:
    """Read the source file, in the child process in real use (O-90)."""

    def run(call: StepCall) -> Document:
        payloads = call.raw[RawKind.SOURCE_FILE]
        if len(payloads) != 1:
            raise ValueError("a review has one source file")
        if already_read is not None:
            return already_read
        try:
            return reader(payloads[0], name=source_name)
        except UnreadableFileError:
            if call.cancel():
                raise ReviewCancelled({"review_id": call.review_id, "step": "read"}) from None
            raise

    return StepSpec(
        name="read",
        version=1,
        output_shape=Document,
        output_many=False,
        prompt_hash=None,
        raw_inputs=(RawKind.SOURCE_FILE,),
        step_inputs=(),
        run=run,
    )


def split_step() -> StepSpec:
    """Split the document into clauses."""

    def run(call: StepCall) -> tuple[Clause, ...]:
        return split_clauses(_document(call.outputs["read"]))

    return StepSpec(
        name="split",
        version=1,
        output_shape=Clause,
        output_many=True,
        prompt_hash=None,
        raw_inputs=(),
        step_inputs=("read",),
        run=run,
    )


def links_step() -> StepSpec:
    """Map cross-references, terms and overrides."""

    def run(call: StepCall) -> LinkMap:
        document = _document(call.outputs["read"])
        clauses = _clauses(call.outputs["split"])
        return map_links(document, clauses)

    return StepSpec(
        name="links",
        version=1,
        output_shape=LinkMap,
        output_many=False,
        prompt_hash=None,
        raw_inputs=(),
        step_inputs=("read", "split"),
        run=run,
    )


def find_step(*, detector: PiiDetector) -> StepSpec:
    """Find personal data with the code finders and the detector."""

    def run(call: StepCall) -> tuple[PiiSuggestion, ...]:
        case = PrivacyInput(
            document=_document(call.outputs["read"]),
            clauses=_clauses(call.outputs["split"]),
            parties=(),
            terms=_links(call.outputs["links"]).terms,
        )
        return find_personal_data(case, detector)

    return StepSpec(
        name="find",
        version=2,
        output_shape=PiiSuggestion,
        output_many=True,
        prompt_hash=None,
        raw_inputs=(),
        step_inputs=("read", "split", "links"),
        run=run,
    )


def group_step() -> StepSpec:
    """Group the variants of one name into numbered placeholders."""

    def run(call: StepCall) -> tuple[PlaceholderEntity, ...]:
        document = _document(call.outputs["read"])
        findings = _findings(call.outputs["find"])
        return group_entities(document, findings)

    return StepSpec(
        name="group",
        version=1,
        output_shape=PlaceholderEntity,
        output_many=True,
        prompt_hash=None,
        raw_inputs=(),
        step_inputs=("read", "find"),
        run=run,
    )


def anonymise_step() -> StepSpec:
    """Replace the confirmed entities with their placeholders."""

    def run(call: StepCall) -> PlaceholderText:
        payloads = call.raw[RawKind.CONFIRMED_PLACEHOLDERS]
        if not payloads:
            raise ValueError("a sent review has a confirmed privacy check")
        shape: Any = tuple[PlaceholderEntity, ...]
        entities = decode(payloads[-1], shape, part="confirmed_placeholders")
        document = _document(call.outputs["read"])
        return anonymise(document, entities)

    return StepSpec(
        name="anonymise",
        version=1,
        output_shape=PlaceholderText,
        output_many=False,
        prompt_hash=None,
        raw_inputs=(RawKind.CONFIRMED_PLACEHOLDERS,),
        step_inputs=("read",),
        run=run,
    )


def sent_text_step() -> StepSpec:
    """Build the text sent to the AI, with its map to the placeholder text."""

    def run(call: StepCall) -> SentTextRecord:
        document = _document(call.outputs["read"])
        placeholder = _placeholder(call.outputs["anonymise"])
        sent = build_sent_text(placeholder, document.hidden, document.furniture)
        return SentTextRecord(text=sent.text, to_placeholder=sent.to_placeholder)

    return StepSpec(
        name="sent_text",
        version=1,
        output_shape=SentTextRecord,
        output_many=False,
        prompt_hash=None,
        raw_inputs=(),
        step_inputs=("read", "anonymise"),
        run=run,
    )


def draft_steps(
    *,
    source_name: str,
    reader: Reader,
    detector: PiiDetector,
    already_read: Document | None = None,
) -> tuple[StepSpec, ...]:
    """The steps of a Draft."""

    return (
        read_step(source_name=source_name, reader=reader, already_read=already_read),
        split_step(),
        links_step(),
        find_step(detector=detector),
        group_step(),
    )


def sent_steps(
    *,
    source_name: str,
    reader: Reader,
    detector: PiiDetector,
    extra: Sequence[StepSpec] = (),
) -> tuple[StepSpec, ...]:
    """The steps of a sent review, and any stand-in step a test adds."""

    draft = draft_steps(source_name=source_name, reader=reader, detector=detector)
    return (*draft, anonymise_step(), sent_text_step(), *extra)


def _document(value: object) -> Document:
    if not isinstance(value, Document):
        raise TypeError("the read step did not return a document")
    return value


def _clauses(value: object) -> tuple[Clause, ...]:
    if not isinstance(value, tuple) or not all(isinstance(item, Clause) for item in value):
        raise TypeError("the split step did not return clauses")
    return value


def _links(value: object) -> LinkMap:
    if not isinstance(value, LinkMap):
        raise TypeError("the links step did not return a link map")
    return value


def _placeholder(value: object) -> PlaceholderText:
    if not isinstance(value, PlaceholderText):
        raise TypeError("the anonymise step did not return placeholder text")
    return value


def _findings(value: object) -> tuple[PiiSuggestion, ...]:
    if not isinstance(value, tuple) or not all(isinstance(item, PiiSuggestion) for item in value):
        raise TypeError("the find step did not return suggestions")
    return value
