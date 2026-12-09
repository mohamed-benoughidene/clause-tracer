"""The steps of a review (S6-M5-T6; O-46, O-87, O-88, O-90, Q-B8).

The `find` step is version 2 (stage 7: its input now includes what the
detector found) and `sent_text` is version 2 (stage 8: it keeps both maps of
the sent text). The other steps are version 1. A Draft runs read, split,
links, find and group; a sent review adds anonymise, which reads the
confirmed privacy list, sent_text, which builds the text that leaves the
computer, and match, the AI step that matches the positions against it.
"""

import tomllib
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.checking.extraction import EXTRACT_PROMPT_HASH, extract_values
from clause_tracer.checking.judging import JUDGE_PROMPT_HASH, judge_positions
from clause_tracer.checking.matching import MATCH_PROMPT_HASH, ClauseText, match_positions
from clause_tracer.checking.requests import CallSettings as CheckingCallSettings
from clause_tracer.checking.sent_text import SentText, build_sent_text, sent_span_of
from clause_tracer.checking.word_search import WordList
from clause_tracer.cli.ai_adapter import CallerAiClient
from clause_tracer.cli.names import hide_names
from clause_tracer.cli.starter import load_starter
from clause_tracer.cli.steps import StepCall, StepSpec
from clause_tracer.core import (
    Clause,
    Document,
    ExtractionOutcome,
    JudgeOutcome,
    LinkMap,
    MatchOutcome,
    PiiDetector,
    PiiSuggestion,
    PlaceholderEntity,
    PlaceholderText,
    Playbook,
    PositionId,
    RawKind,
    ReviewCancelled,
    SentenceId,
    SentTextRecord,
    Span,
    UnreadableFileError,
    original_to_sent_span,
)
from clause_tracer.ingest import split_clauses
from clause_tracer.links import map_links
from clause_tracer.privacy import (
    PrivacyInput,
    anonymise,
    find_personal_data,
    governing_law_places,
    group_entities,
    map_to_original,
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
        return SentTextRecord(
            text=sent.text,
            to_placeholder=sent.to_placeholder,
            to_placeholder_end=sent.to_placeholder_end,
        )

    return StepSpec(
        name="sent_text",
        version=2,
        output_shape=SentTextRecord,
        output_many=False,
        prompt_hash=None,
        raw_inputs=(),
        step_inputs=("read", "anonymise"),
        run=run,
    )


STARTER_KEYWORDS = Path(__file__).parent / "starters" / "starter_keywords.toml"


def _starter_word_lists(playbook: Playbook) -> dict[PositionId, WordList]:
    """The word list of each position that is unchanged from the starter.

    A position keeps its list only when both its id and its topic equal those
    of the starter position. The whole-playbook flag is not used, so one
    edited position loses its list and the others keep theirs (S8-M4-T4).
    """

    data = tomllib.loads(STARTER_KEYWORDS.read_text(encoding="utf-8"))
    words: dict[str, list[str]] = data["words"]
    weak: dict[str, list[str]] = data.get("weak_words", {})
    starter_topics = {position.id: position.topic for position in load_starter().positions}
    lists: dict[PositionId, WordList] = {}
    for position in playbook.positions:
        if starter_topics.get(position.id) != position.topic:
            continue
        if position.id not in words:
            continue
        lists[position.id] = WordList(
            words=tuple(words[position.id]),
            weak_words=tuple(weak.get(position.id, ())),
        )
    return lists


def _sent_text(value: object) -> SentText:
    if not isinstance(value, SentTextRecord):
        raise TypeError("the sent_text step did not return its record")
    return SentText(
        text=value.text,
        to_placeholder=value.to_placeholder,
        to_placeholder_end=value.to_placeholder_end,
    )


def _clause_texts(call: StepCall) -> tuple[ClauseText, ...]:
    """Each clause's slice of the sent text, in document order."""

    clauses = _clauses(call.outputs["split"])
    placeholder = _placeholder(call.outputs["anonymise"])
    sent = _sent_text(call.outputs["sent_text"])
    texts: list[ClauseText] = []
    for clause in clauses:
        placeholder_span = original_to_sent_span(placeholder.segments, clause.span)
        text = ""
        if placeholder_span is not None:
            sent_span = sent_span_of(sent, placeholder_span)
            if sent_span is not None:
                text = sent.text[sent_span.start : sent_span.end]
        texts.append(
            ClauseText(
                clause_id=clause.id,
                number=clause.number or "",
                heading=clause.heading or "",
                text=text,
            )
        )
    return tuple(texts)


def match_step() -> StepSpec:
    """Match the playbook positions against the sent clauses."""

    def run(call: StepCall) -> MatchOutcome:
        if call.ai is None:
            raise ValueError("an AI step needs an AI caller")
        settings = call.settings
        if settings is None:
            raise ValueError("an AI step needs its settings")
        payloads = call.raw[RawKind.PLAYBOOK_SNAPSHOT]
        if not payloads:
            raise ValueError("the match step needs the playbook snapshot")
        playbook = decode(payloads[-1], Playbook, part="playbook_snapshot")
        return match_positions(
            positions=playbook.positions,
            clauses=_clause_texts(call),
            word_lists=_starter_word_lists(playbook),
            hide_names=hide_names(call.outputs),
            ai=CallerAiClient(call.ai),
            settings=CheckingCallSettings(
                model=settings.model,
                privacy_mode=settings.privacy_mode,
            ),
            cancel=call.cancel,
        )

    return StepSpec(
        name="match",
        version=1,
        output_shape=MatchOutcome,
        output_many=False,
        prompt_hash=MATCH_PROMPT_HASH,
        raw_inputs=(RawKind.PLAYBOOK_SNAPSHOT,),
        step_inputs=("read", "split", "links", "anonymise", "sent_text"),
        run=run,
        prompt_steps=("match_position", "match_clause", "match_pair"),
    )


def _match_outcome(value: object) -> MatchOutcome:
    if not isinstance(value, MatchOutcome):
        raise TypeError("the match step did not return its outcome")
    return value


def _sentence_spans(call: StepCall) -> dict[SentenceId, Span]:
    """The span of every sentence in the coordinates of the sent text."""

    clauses = _clauses(call.outputs["split"])
    placeholder = _placeholder(call.outputs["anonymise"])
    sent = _sent_text(call.outputs["sent_text"])
    spans: dict[SentenceId, Span] = {}
    for clause in clauses:
        for sentence in clause.sentences:
            placeholder_span = original_to_sent_span(placeholder.segments, sentence.span)
            if placeholder_span is None:
                continue
            sent_span = sent_span_of(sent, placeholder_span)
            if sent_span is not None:
                spans[sentence.id] = sent_span
    return spans


def extract_step() -> StepSpec:
    """Extract the value of each matched position from the sent clauses."""

    def run(call: StepCall) -> ExtractionOutcome:
        if call.ai is None:
            raise ValueError("an AI step needs an AI caller")
        settings = call.settings
        if settings is None:
            raise ValueError("an AI step needs its settings")
        payloads = call.raw[RawKind.PLAYBOOK_SNAPSHOT]
        if not payloads:
            raise ValueError("the extract step needs the playbook snapshot")
        playbook = decode(payloads[-1], Playbook, part="playbook_snapshot")
        placeholder = _placeholder(call.outputs["anonymise"])

        def to_original(span: Span) -> Span | None:
            try:
                return map_to_original(placeholder, span)
            except ValueError:
                return None

        return extract_values(
            positions=playbook.positions,
            matches=_match_outcome(call.outputs["match"]),
            clause_texts=_clause_texts(call),
            clause_records=_clauses(call.outputs["split"]),
            sent=_sent_text(call.outputs["sent_text"]),
            sentence_spans=_sentence_spans(call),
            map_to_original=to_original,
            document=_document(call.outputs["read"]),
            find_places=governing_law_places,
            hide_names=hide_names(call.outputs),
            ai=CallerAiClient(call.ai),
            settings=CheckingCallSettings(
                model=settings.model,
                privacy_mode=settings.privacy_mode,
            ),
            cancel=call.cancel,
        )

    return StepSpec(
        name="extract",
        version=1,
        output_shape=ExtractionOutcome,
        output_many=False,
        prompt_hash=EXTRACT_PROMPT_HASH,
        raw_inputs=(RawKind.PLAYBOOK_SNAPSHOT,),
        step_inputs=("match", "sent_text", "split", "read", "anonymise"),
        run=run,
        prompt_steps=("extract", "governing_law"),
    )


def judge_step() -> StepSpec:
    """Judge the level of each matched words position."""

    def run(call: StepCall) -> JudgeOutcome:
        if call.ai is None:
            raise ValueError("an AI step needs an AI caller")
        settings = call.settings
        if settings is None:
            raise ValueError("an AI step needs its settings")
        payloads = call.raw[RawKind.PLAYBOOK_SNAPSHOT]
        if not payloads:
            raise ValueError("the judge step needs the playbook snapshot")
        playbook = decode(payloads[-1], Playbook, part="playbook_snapshot")
        placeholder = _placeholder(call.outputs["anonymise"])

        def to_original(span: Span) -> Span | None:
            try:
                return map_to_original(placeholder, span)
            except ValueError:
                return None

        return judge_positions(
            positions=playbook.positions,
            matches=_match_outcome(call.outputs["match"]),
            clause_texts=_clause_texts(call),
            clause_records=_clauses(call.outputs["split"]),
            sent=_sent_text(call.outputs["sent_text"]),
            sentence_spans=_sentence_spans(call),
            map_to_original=to_original,
            document=_document(call.outputs["read"]),
            hide_names=hide_names(call.outputs),
            ai=CallerAiClient(call.ai),
            settings=CheckingCallSettings(
                model=settings.model,
                privacy_mode=settings.privacy_mode,
            ),
            cancel=call.cancel,
        )

    return StepSpec(
        name="judge",
        version=1,
        output_shape=JudgeOutcome,
        output_many=False,
        prompt_hash=JUDGE_PROMPT_HASH,
        raw_inputs=(RawKind.PLAYBOOK_SNAPSHOT,),
        step_inputs=("match", "sent_text", "split", "read", "anonymise"),
        run=run,
        prompt_steps=("judge",),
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
    return (
        *draft,
        anonymise_step(),
        sent_text_step(),
        *extra,
        match_step(),
        extract_step(),
        judge_step(),
    )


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
