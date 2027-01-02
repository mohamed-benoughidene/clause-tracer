"""The steps of a review (S6-M5-T6; O-46, O-87, O-88, O-90, Q-B8).

The `find` step is version 4 (stage 10: it releases the role words and the
side words), `group` is version 2 (stage 9: it applies the saved changes
to the list), `sent_text` is version 2 (stage 8: it keeps both maps of
the sent text), and `read` is version 2 (stage 8: its output can hold the
look-alike warning). `split` is version 2 (stage 12a: it applies the clause
fixes). The other steps are version 1. A Draft runs read, split,
links, find and group; a sent review adds anonymise, which reads the
confirmed privacy list, sent_text, which builds the text that leaves the
computer, and match, the AI step that matches the positions against it.
"""

import tomllib
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any, Final, Literal

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.checking.ai_text import (
    SAMPLE_LINES_PATH,
    TEXT_PROMPT_HASH,
    WORDS_NOTE_PROMPT,
    write_ai_text,
)
from clause_tracer.checking.clause_types import CLAUSE_TYPE_PROMPT_HASH, sort_not_covered
from clause_tracer.checking.extraction import EXTRACT_PROMPT_HASH, extract_values
from clause_tracer.checking.judging import JUDGE_PROMPT_HASH, judge_positions
from clause_tracer.checking.matching import (
    CLAUSE_BATCH_SIZE,
    MATCH_PROMPT_HASH,
    ClauseText,
    match_positions,
)
from clause_tracer.checking.panel import TEMPLATES_PATH, build_panel, load_templates
from clause_tracer.checking.requests import CallSettings as CheckingCallSettings
from clause_tracer.checking.sent_text import SentText, build_sent_text, sent_span_of
from clause_tracer.checking.values import CONDITION_WORDS_PATH
from clause_tracer.checking.word_search import WordList
from clause_tracer.cli.ai_adapter import CallerAiClient
from clause_tracer.cli.labelling import label_inputs
from clause_tracer.cli.names import hide_names
from clause_tracer.cli.rewrite_gate import GateClear, gate_text
from clause_tracer.cli.starter import load_starter
from clause_tracer.cli.steps import StepCall, StepSpec
from clause_tracer.core import (
    CallInputs,
    CheckedValue,
    Clause,
    ClauseFix,
    ClauseId,
    ClauseTypes,
    Document,
    Evidence,
    ExtractionOutcome,
    JudgedLevel,
    JudgeOutcome,
    Level,
    LinkMap,
    MatchFound,
    MatchOutcome,
    MatchResult,
    MatchUnconfirmed,
    NumberRule,
    Party,
    PiiDetector,
    PiiSuggestion,
    PlaceholderEntity,
    PlaceholderText,
    Playbook,
    Position,
    PositionId,
    PositionPanel,
    PositionType,
    PrivacyCorrection,
    RawKind,
    ReasonCode,
    ReviewCancelled,
    ScanContext,
    SentenceId,
    SentTextRecord,
    Span,
    StepInputs,
    ToolLabel,
    UnreadableFileError,
    WrittenBy,
    clauses_deciding_first,
    judged_deciding_first,
    label_all,
    original_to_sent_span,
    unreadable_spans,
    values_deciding_first,
)
from clause_tracer.core.scans import NUMBER_PATTERN, PLACEHOLDER_PATTERN
from clause_tracer.ingest import read_file, split_clauses_with_fixes
from clause_tracer.links import map_links
from clause_tracer.privacy import (
    PrivacyInput,
    anonymise,
    apply_corrections,
    find_personal_data,
    governing_law_places,
    group_entities,
    map_to_original,
    regroup_entities,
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
        version=2,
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
        fixes = tuple(
            decode(payload, ClauseFix, part="clause_fix")
            for payload in call.raw[RawKind.CLAUSE_FIX]
        )
        return split_clauses_with_fixes(_document(call.outputs["read"]), fixes)

    return StepSpec(
        name="split",
        version=2,
        output_shape=Clause,
        output_many=True,
        prompt_hash=None,
        raw_inputs=(RawKind.CLAUSE_FIX,),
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


def find_step(*, detector: PiiDetector, side_words: frozenset[str] = frozenset()) -> StepSpec:
    """Find personal data with the code finders and the detector."""

    def run(call: StepCall) -> tuple[PiiSuggestion, ...]:
        payloads = call.raw[RawKind.PARTY_DETAILS]
        parties: tuple[Party, ...] = ()
        if payloads:
            parties = decode(payloads[-1], tuple[Party, ...], part="party_details")
        case = PrivacyInput(
            document=_document(call.outputs["read"]),
            clauses=_clauses(call.outputs["split"]),
            parties=parties,
            terms=_links(call.outputs["links"]).terms,
        )
        return find_personal_data(case, detector, side_words)

    return StepSpec(
        name="find",
        version=4,
        output_shape=PiiSuggestion,
        output_many=True,
        prompt_hash=None,
        raw_inputs=(RawKind.PARTY_DETAILS,),
        step_inputs=("read", "split", "links"),
        run=run,
    )


def group_step() -> StepSpec:
    """Group the variants of one name into numbered placeholders."""

    def run(call: StepCall) -> tuple[PlaceholderEntity, ...]:
        document = _document(call.outputs["read"])
        clauses = _clauses(call.outputs["split"])
        findings = _findings(call.outputs["find"])
        corrections = tuple(
            decode(payload, PrivacyCorrection, part="privacy_correction")
            for payload in call.raw[RawKind.PRIVACY_CORRECTION]
        )
        corrected = apply_corrections(document.text, findings, corrections, clauses)
        grouped = group_entities(document, corrected)
        return regroup_entities(document, grouped, corrections)

    return StepSpec(
        name="group",
        version=2,
        output_shape=PlaceholderEntity,
        output_many=True,
        prompt_hash=None,
        raw_inputs=(RawKind.PRIVACY_CORRECTION,),
        step_inputs=("read", "split", "find"),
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
STARTER_HELP = Path(__file__).parent / "starters" / "starter_help.toml"


def starter_word_lists(playbook: Playbook) -> dict[PositionId, WordList]:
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


def starter_help(playbook: Playbook) -> dict[PositionId, str]:
    """The help text of each position that is unchanged from the starter.

    A position keeps its text only when its id, its topic and its rule equal
    those of the starter position. Its missing level and its why note may
    differ. An imported playbook can't carry a text (S10B-M2-T1).
    """

    data = tomllib.loads(STARTER_HELP.read_text(encoding="utf-8"))
    texts: dict[str, str] = data["help"]
    starter = {position.id: position for position in load_starter().positions}
    helps: dict[PositionId, str] = {}
    for position in playbook.positions:
        original = starter.get(position.id)
        if original is None or position.id not in texts:
            continue
        if original.topic != position.topic or original.rule != position.rule:
            continue
        helps[position.id] = texts[position.id]
    return helps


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
    hide = hide_names(call.outputs)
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
                heading=hide(clause.heading or ""),
                text=text,
            )
        )
    return tuple(texts)


def match_step(batch_size: int = CLAUSE_BATCH_SIZE) -> StepSpec:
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
            word_lists=starter_word_lists(playbook),
            hide_names=hide_names(call.outputs),
            ai=CallerAiClient(call.ai),
            settings=CheckingCallSettings(
                model=settings.model,
                privacy_mode=settings.privacy_mode,
            ),
            cancel=call.cancel,
            batch_size=batch_size,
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
        data_files=(STARTER_KEYWORDS,),
    )


def _match_outcome(value: object) -> MatchOutcome:
    if not isinstance(value, MatchOutcome):
        raise TypeError("the match step did not return its outcome")
    return value


def _extraction_outcome(value: object) -> ExtractionOutcome:
    if not isinstance(value, ExtractionOutcome):
        raise TypeError("the extract step did not return its outcome")
    return value


def _judge_outcome(value: object) -> JudgeOutcome:
    if not isinstance(value, JudgeOutcome):
        raise TypeError("the judge step did not return its outcome")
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
            word_lists=starter_word_lists(playbook),
            side=playbook.side,
            help_texts=starter_help(playbook),
            ai=CallerAiClient(call.ai),
            settings=CheckingCallSettings(
                model=settings.model,
                privacy_mode=settings.privacy_mode,
            ),
            cancel=call.cancel,
        )

    return StepSpec(
        name="extract",
        version=2,
        output_shape=ExtractionOutcome,
        output_many=False,
        prompt_hash=EXTRACT_PROMPT_HASH,
        raw_inputs=(RawKind.PLAYBOOK_SNAPSHOT,),
        step_inputs=("match", "sent_text", "split", "read", "anonymise"),
        run=run,
        prompt_steps=("extract", "governing_law"),
        data_files=(STARTER_KEYWORDS, STARTER_HELP, CONDITION_WORDS_PATH),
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
            side=playbook.side,
            help_texts=starter_help(playbook),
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
        data_files=(STARTER_HELP,),
    )


def _match_clause_ids(result: MatchResult) -> tuple[ClauseId, ...]:
    """The clauses a match names, confirmed or to read."""

    if isinstance(result, MatchFound):
        return result.clause_ids
    if isinstance(result, MatchUnconfirmed):
        return result.clauses_to_read
    return ()


def _needs_ai_text(position: Position, label: ToolLabel, values: Sequence[CheckedValue]) -> bool:
    """True for a judged words label, or an unsure label with a vague value."""

    judged_words = (
        position.type is PositionType.WORDS
        and label.written_by is WrittenBy.AI
        and label.level is not Level.UNSURE
    )
    vague_value = label.level is Level.UNSURE and any(
        value.vague or ReasonCode.VAGUE_WORDING in value.reasons for value in values
    )
    return judged_words or vague_value


def _quote_evidence(label: ToolLabel, values: Sequence[CheckedValue]) -> Evidence | None:
    """The first confirmed evidence of the label, or of its values."""

    found = list(label.evidence)
    if not found:
        found = [value.evidence for value in values if value.evidence is not None]
    return found[0] if found else None


def _clauses_that_set(levels: Sequence[JudgedLevel]) -> tuple[ClauseId, ...]:
    """The clauses that set a level: each named clause, and each clause that holds its quote.

    Output: each id once, in the order first seen (S10B-M4-T2).
    """

    named = [level.clause_id for level in levels]
    holding = [level.evidence.clause_id for level in levels if level.evidence is not None]
    return tuple(dict.fromkeys([*named, *holding]))


def _evidence_quote(document: Document, label: ToolLabel, values: Sequence[CheckedValue]) -> str:
    """The first confirmed quote of the label, or of its values, as text."""

    evidence = _quote_evidence(label, values)
    if evidence is None:
        return ""
    return document.text[evidence.quote.start : evidence.quote.end]


def _text_scan_context(
    *,
    kind: str,
    position: Position,
    label: ToolLabel,
    quote: str,
    placeholder: PlaceholderText,
    link_map: LinkMap,
    clause_numbers: Mapping[ClauseId, str | None],
    clause_ids: tuple[ClauseId, ...],
) -> ScanContext:
    """What the AI text of one panel is scanned against (S8-M6-T5)."""

    number_rule = position.rule if isinstance(position.rule, NumberRule) else None
    return ScanContext(
        label=label.level if kind == "words" else None,
        allowed_numbers=tuple(
            Decimal(match.group(0).replace(",", "")) for match in NUMBER_PATTERN.finditer(quote)
        ),
        acceptable_limits=(number_rule.acceptable_limit,) if number_rule is not None else (),
        known_placeholders=tuple(
            match.group(0) for match in PLACEHOLDER_PATTERN.finditer(placeholder.text)
        ),
        defined_roles=tuple(term.term for term in link_map.terms),
        clause_numbers=tuple(
            number
            for clause_id in clause_ids
            if (number := clause_numbers.get(clause_id)) is not None
        ),
        quote=quote,
        source_text=None,
        instruction_given=False,
    )


def _why_notes(raw: Mapping[RawKind, tuple[bytes, ...]]) -> Mapping[str, str]:
    """The notes of the run, by position id; none when no record is saved."""

    payloads = raw.get(RawKind.WHY_NOTES, ())
    if not payloads:
        return {}
    return decode(payloads[-1], dict[str, str], part="why_notes")


def _parties(raw: Mapping[RawKind, tuple[bytes, ...]]) -> tuple[Party, ...]:
    """The parties of the review, which the note gate reads; none when not saved."""

    payloads = raw.get(RawKind.PARTY_DETAILS, ())
    if not payloads:
        return ()
    return decode(payloads[-1], tuple[Party, ...], part="party_details")


def _sendable_note(
    note: str | None,
    *,
    kind: str,
    outputs: Mapping[str, object],
    parties: tuple[Party, ...],
    detector: PiiDetector,
) -> str | None:
    """The note as it may go to the AI, or None: only a words label gets a note.

    The known names are replaced first. A note with a personal item that the
    user has not confirmed is not sent (12d-M3-T1, Spec 8.1).
    """

    if note is None or kind != "words":
        return None
    cleared = gate_text(text=note, outputs=outputs, parties=parties, detector=detector)
    return cleared.text if isinstance(cleared, GateClear) else None


def text_step(*, detector: PiiDetector) -> StepSpec:
    """Write every panel of the review: code words, and the AI text it needs."""

    def run(call: StepCall) -> tuple[PositionPanel, ...]:
        if call.ai is None:
            raise ValueError("an AI step needs an AI caller")
        settings = call.settings
        if settings is None:
            raise ValueError("an AI step needs its settings")
        payloads = call.raw[RawKind.PLAYBOOK_SNAPSHOT]
        if not payloads:
            raise ValueError("the text step needs the playbook snapshot")
        playbook = decode(payloads[-1], Playbook, part="playbook_snapshot")
        notes = _why_notes(call.raw)
        parties = _parties(call.raw)
        document = _document(call.outputs["read"])
        clauses = _clauses(call.outputs["split"])
        matches = _match_outcome(call.outputs["match"])
        extraction = _extraction_outcome(call.outputs["extract"])
        judged = _judge_outcome(call.outputs["judge"])
        link_map = _links(call.outputs["links"])
        placeholder = _placeholder(call.outputs["anonymise"])
        templates = load_templates(TEMPLATES_PATH)
        hide = hide_names(call.outputs)
        inputs = label_inputs(
            playbook=playbook,
            matches=matches,
            extraction=extraction,
            judged=judged,
            link_map=link_map,
            clauses=clauses,
        )
        unreadable = unreadable_spans(document)
        labels = label_all(playbook, inputs, unreadable)
        clause_numbers = {clause.id: clause.number for clause in clauses}
        clause_headings = {clause.id: clause.heading for clause in clauses}
        clause_texts = {
            clause.id: document.text[clause.span.start : clause.span.end] for clause in clauses
        }
        ai = CallerAiClient(call.ai)
        checking_settings = CheckingCallSettings(
            model=settings.model,
            privacy_mode=settings.privacy_mode,
        )
        panels: list[PositionPanel] = []
        for position, item, label in zip(playbook.positions, inputs, labels, strict=True):
            ai_parts = None
            values = values_deciding_first(item, unreadable)
            judged_levels = judged_deciding_first(item, unreadable)
            if _needs_ai_text(position, label, values):
                kind: Literal["words", "vague"] = (
                    "words" if position.type is PositionType.WORDS else "vague"
                )
                raw_quote = _evidence_quote(document, label, values)
                evidence = _quote_evidence(label, values)
                if raw_quote and evidence is not None:
                    quote = hide(raw_quote)
                    why_note = _sendable_note(
                        notes.get(str(position.id)),
                        kind=kind,
                        outputs=call.outputs,
                        parties=parties,
                        detector=detector,
                    )
                    # The AI names the clause that the quote comes from.
                    clause_ids = clauses_deciding_first(
                        _match_clause_ids(item.match), evidence.clause_id
                    )
                    clause_number = clause_numbers.get(clause_ids[0]) if clause_ids else None
                    ai_parts = write_ai_text(
                        kind=kind,
                        position=position,
                        label_level=label.level if kind == "words" else None,
                        evidence_quote=quote,
                        clause_number=clause_number,
                        context=_text_scan_context(
                            kind=kind,
                            position=position,
                            label=label,
                            quote=quote,
                            placeholder=placeholder,
                            link_map=link_map,
                            clause_numbers=clause_numbers,
                            clause_ids=clause_ids,
                        ),
                        detector=detector,
                        ai=ai,
                        settings=checking_settings,
                        hide_names=hide,
                        why_note=why_note,
                    )
            panels.append(
                build_panel(
                    position=position,
                    label=label,
                    values=values,
                    first_clause=judged_levels[0].clause_id if judged_levels else None,
                    match=item.match,
                    templates=templates,
                    snapshot_is_starter=playbook.starter,
                    clause_numbers=clause_numbers,
                    clause_headings=clause_headings,
                    ai_parts=ai_parts,
                    clause_texts=clause_texts,
                    judged_clauses=_clauses_that_set(judged_levels),
                )
            )
        return tuple(panels)

    return StepSpec(
        name="text",
        version=2,
        output_shape=PositionPanel,
        output_many=True,
        prompt_hash=TEXT_PROMPT_HASH,
        raw_inputs=(RawKind.PLAYBOOK_SNAPSHOT,),
        step_inputs=(
            "judge",
            "extract",
            "match",
            "sent_text",
            "split",
            "read",
            "anonymise",
            "links",
        ),
        run=run,
        prompt_steps=("words_text", "vague_text"),
        data_files=(TEMPLATES_PATH, SAMPLE_LINES_PATH),
        optional_raw_inputs=(RawKind.WHY_NOTES,),
        context_raw_inputs=(RawKind.PARTY_DETAILS,),
        optional_prompt_hash=WORDS_NOTE_PROMPT.sha256,
    )


CLAUSE_TYPES = Path(__file__).parent / "starters" / "clause_types.toml"


def _clause_type_entries() -> tuple[tuple[str, str], ...]:
    """The owner's closed list as (name, hint), in file order."""

    data = tomllib.loads(CLAUSE_TYPES.read_text(encoding="utf-8"))
    return tuple((entry["name"], entry["hint"]) for entry in data["type"])


def types_step() -> StepSpec:
    """Give a type to each clause the playbook does not cover."""

    def run(call: StepCall) -> ClauseTypes:
        if call.ai is None:
            raise ValueError("an AI step needs an AI caller")
        settings = call.settings
        if settings is None:
            raise ValueError("an AI step needs its settings")
        matches = _match_outcome(call.outputs["match"])
        matched: set[ClauseId] = set()
        for item in matches.matches:
            matched.update(_match_clause_ids(item.result))
        return sort_not_covered(
            clauses=_clause_texts(call),
            matched=matched,
            governing_law=matches.governing_law,
            types=_clause_type_entries(),
            ai=CallerAiClient(call.ai),
            settings=CheckingCallSettings(
                model=settings.model,
                privacy_mode=settings.privacy_mode,
            ),
            hide_names=hide_names(call.outputs),
            cancel=call.cancel,
        )

    return StepSpec(
        name="types",
        version=2,
        output_shape=ClauseTypes,
        output_many=False,
        prompt_hash=CLAUSE_TYPE_PROMPT_HASH,
        raw_inputs=(),
        step_inputs=("match", "extract", "sent_text", "split", "read", "anonymise"),
        run=run,
        data_files=(CLAUSE_TYPES,),
        prompt_steps=("clause_type",),
    )


def draft_steps(
    *,
    source_name: str,
    reader: Reader,
    detector: PiiDetector,
    already_read: Document | None = None,
    side_words: frozenset[str] = frozenset(),
) -> tuple[StepSpec, ...]:
    """The steps of a Draft."""

    return (
        read_step(source_name=source_name, reader=reader, already_read=already_read),
        split_step(),
        links_step(),
        find_step(detector=detector, side_words=side_words),
        group_step(),
    )


# The names of the sent steps that make an AI call. Test: they equal the names with a
# prompt_hash in `sent_steps`. Callers that need only the names use this, not the steps.
AI_STEP_NAMES: frozenset[str] = frozenset({"match", "extract", "judge", "text", "types"})


def sent_steps(
    *,
    source_name: str,
    reader: Reader,
    detector: PiiDetector,
    extra: Sequence[StepSpec] = (),
    side_words: frozenset[str] = frozenset(),
) -> tuple[StepSpec, ...]:
    """The steps of a sent review, and any stand-in step a test adds."""

    draft = draft_steps(
        source_name=source_name, reader=reader, detector=detector, side_words=side_words
    )
    return (
        *draft,
        anonymise_step(),
        sent_text_step(),
        *extra,
        match_step(),
        extract_step(),
        judge_step(),
        text_step(detector=detector),
        types_step(),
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


# The writing steps, which save their own AI records outside `sent_steps` (S12D-M2-T3).
WRITING_STEPS: Final = ("rewrite", "message_rewrite", "new_clause")


def production_input_classes() -> dict[str, type[StepInputs]]:
    """The input class of every step that can save an AI record, for the real app.

    One place for `build_cli_env`, the engine command, the paid tools and the tests. The
    store reads back a record only with the class of its step, so a missing step is
    StorageCorruptError when the record is read.
    """

    classes = ai_input_classes()
    for name in WRITING_STEPS:
        classes[name] = CallInputs
    return classes


def ai_input_classes() -> dict[str, type[StepInputs]]:
    """The input class of every prompt step, taken from the real steps (S9-M5-T5).

    The store needs one for each prompt-step name, or it cannot read a saved AI
    record (StorageCorruptError). The list comes from `sent_steps`, so a new
    prompt step is registered by adding it there.
    """

    classes: dict[str, type[StepInputs]] = {}
    steps = sent_steps(source_name="", reader=read_file, detector=NoDetector())
    for step in steps:
        if step.prompt_hash is None:
            continue
        for name in step.prompt_steps or (step.name,):
            classes[name] = CallInputs
    return classes
