"""The text step: a panel for every label, and the AI text only when needed (S8-M6-T5)."""

import dataclasses
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal

from clause_tracer.adapters.storage.codec import encode
from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli.pipeline import text_step
from clause_tracer.cli.steps import CallSettings, StepCall
from clause_tracer.cli.tests.steps_for_tests import never_cancelled
from clause_tracer.core import (
    AiReply,
    AiRequest,
    CheckedValue,
    Clause,
    ClauseId,
    Direction,
    Document,
    Evidence,
    ExtractionOutcome,
    FakePiiDetector,
    FileKind,
    JudgedLevel,
    JudgeOutcome,
    Level,
    LinkMap,
    MatchFound,
    MatchOutcome,
    NothingFound,
    NumberRule,
    PanelPart,
    PiiSource,
    PiiSuggestion,
    PlaceholderEntity,
    PlaceholderKind,
    PlaceholderText,
    Playbook,
    PlaybookId,
    Position,
    PositionId,
    PositionMatch,
    PositionPanel,
    PositionType,
    PrivacyMode,
    RawKind,
    ReviewId,
    Segment,
    SegmentKind,
    Sentence,
    SentenceId,
    SentTextRecord,
    SourceFile,
    Span,
    Unit,
    WordsRule,
    WrittenBy,
)
from clause_tracer.privacy import replace_known_names

REVIEW = ReviewId("review-1")
TEXT = "The Developer pays within 30 days."
WHOLE = Span(start=0, end=len(TEXT))


class RecordingCaller:
    """An AiCaller that records each request and answers from a script."""

    def __init__(self, replies: Mapping[str, Sequence[str]]) -> None:
        self._ai = ScriptedAi(replies)
        self.requests: list[AiRequest] = []

    def call(self, build: Callable[[CallSettings], AiRequest], *, attempt: int) -> AiReply:
        request = build(CallSettings(model="m1", privacy_mode=PrivacyMode.ON))
        self.requests.append(request)
        return self._ai.complete(request)


def _document(text: str = TEXT) -> Document:
    return Document(
        schema_version=1,
        source=SourceFile(name="case.txt", kind=FileKind.TEXT, sha256="0" * 64, size=len(text)),
        text=text,
        char_map=(),
        glyphs=(),
        pages=(),
        furniture=(),
        hidden=(),
        undecodable=(),
        tracked_changes=(),
        warnings=(),
    )


def _clause() -> Clause:
    return Clause(
        id=ClauseId("c1"),
        number="1",
        heading=None,
        level=1,
        parent_id=None,
        span=WHOLE,
        numbering_source="test",
        sentences=(Sentence(id=SentenceId("c1.s1"), span=WHOLE),),
    )


def _placeholder() -> PlaceholderText:
    return PlaceholderText(
        text=TEXT,
        entities=(),
        segments=(
            Segment(
                kind=SegmentKind.COPY,
                sent=WHOLE,
                original=WHOLE,
                entity_id=None,
            ),
        ),
    )


def _sent_record() -> SentTextRecord:
    return SentTextRecord(
        text=TEXT,
        to_placeholder=tuple(range(len(TEXT))),
        to_placeholder_end=tuple(range(1, len(TEXT) + 1)),
    )


def _words_position() -> Position:
    return Position(
        id=PositionId("p1"),
        topic="Payment terms",
        type=PositionType.WORDS,
        rule=WordsRule(
            preferred="pays in 15 days",
            acceptable="pays in 30 days",
            walk_away="pays later",
        ),
        missing_level=Level.UNSURE,
        why_note=None,
    )


def _number_position() -> Position:
    return Position(
        id=PositionId("p2"),
        topic="Days until paid",
        type=PositionType.NUMBER,
        rule=NumberRule(
            unit=Unit.DAYS,
            direction=Direction.LOWER_IS_BETTER,
            preferred_limit=Decimal(15),
            acceptable_limit=Decimal(30),
        ),
        missing_level=Level.UNSURE,
        why_note=None,
    )


def _playbook(*positions: Position) -> Playbook:
    return Playbook(
        id=PlaybookId("playbook-1"),
        schema_version=1,
        name="Test",
        side="service provider",
        customer_id=None,
        positions=positions,
        starter=False,
    )


def _matches(results: Mapping[str, object]) -> MatchOutcome:
    return MatchOutcome(
        matches=tuple(
            PositionMatch(position_id=PositionId(position_id), result=result)  # type: ignore[arg-type]
            for position_id, result in results.items()
        ),
        governing_law=(),
        dropped_ids=0,
    )


def _link_map() -> LinkMap:
    return LinkMap(
        references=(),
        terms=(),
        overrides=(),
        outside_documents=(),
        undefined_terms=(),
    )


def _judged(position: Position) -> JudgeOutcome:
    return JudgeOutcome(
        judged=(
            JudgedLevel(
                position_id=position.id,
                clause_id=ClauseId("c1"),
                evidence=Evidence(
                    clause_id=ClauseId("c1"),
                    sentence_ids=(SentenceId("c1.s1"),),
                    quote=WHOLE,
                    placed=True,
                ),
                level=Level.ACCEPTABLE,
            ),
        ),
        failed_positions=(),
        dropped_ids=0,
    )


def _vague_value(position: Position) -> CheckedValue:
    return CheckedValue(
        position_id=position.id,
        clause_id=ClauseId("c1"),
        evidence=None,
        raw_value="reasonable",
        number=None,
        range_high=None,
        unit_as_written=None,
        start_point_as_written=None,
        answer=None,
        condition=None,
        vague=True,
        amount=None,
        total=None,
        reasons=(),
    )


def _extraction(*values: CheckedValue) -> ExtractionOutcome:
    return ExtractionOutcome(
        values=values,
        failed_positions=(),
        dropped_ids=0,
        governing_laws=(),
        unconfirmed_law_clauses=(),
    )


WORDS_REPLY = (
    '{"reason": "The words \\"within\\" give the period.", "reading_1": "One reading.",'
    ' "reading_2": "Another reading.", "question": "Can you confirm?"}'
)
VAGUE_REPLY = (
    '{"reading_1": "One reading.", "reading_2": "Another reading.", "question": "Can you confirm?"}'
)


def _run(
    outputs: Mapping[str, object],
    replies: Mapping[str, Sequence[str]],
    playbook: Playbook,
) -> tuple[tuple[PositionPanel, ...], RecordingCaller]:
    caller = RecordingCaller(replies)
    result = text_step(detector=FakePiiDetector({})).run(
        StepCall(
            review_id=REVIEW,
            raw={RawKind.PLAYBOOK_SNAPSHOT: (encode(playbook),)},
            outputs=outputs,
            ai=caller,
            cancel=never_cancelled,
            settings=CallSettings(model="m1", privacy_mode=PrivacyMode.ON),
        )
    )
    assert isinstance(result, tuple)
    assert all(isinstance(item, PositionPanel) for item in result)
    return result, caller


def _common(
    document: Document,
    match: MatchOutcome,
    extraction: ExtractionOutcome,
    judged: JudgeOutcome,
) -> dict[str, object]:
    return {
        "read": document,
        "split": (_clause(),),
        "links": _link_map(),
        "anonymise": _placeholder(),
        "sent_text": _sent_record(),
        "match": match,
        "extract": extraction,
        "judge": judged,
    }


def test_every_label_has_a_panel() -> None:
    words = _words_position()
    number = _number_position()
    playbook = _playbook(words, number)
    document = _document()
    outputs = _common(
        document,
        _matches(
            {
                "p1": MatchFound(position_id=words.id, clause_ids=(ClauseId("c1"),)),
                "p2": MatchFound(position_id=number.id, clause_ids=(ClauseId("c1"),)),
            }
        ),
        _extraction(_vague_value(number)),
        _judged(words),
    )
    panels, _ = _run(
        outputs,
        {"words_text": [WORDS_REPLY], "vague_text": [VAGUE_REPLY]},
        playbook,
    )
    assert len(panels) == 2
    for panel in panels:
        assert panel.parts


def test_only_judged_words_labels_and_vague_values_call_the_ai() -> None:
    words = _words_position()
    number = _number_position()
    document = _document()

    missing = _common(
        document,
        _matches(
            {
                "p1": NothingFound(position_id=words.id, searches=("position_pass",)),
                "p2": NothingFound(position_id=number.id, searches=("position_pass",)),
            }
        ),
        _extraction(),
        JudgeOutcome(judged=(), failed_positions=(), dropped_ids=0),
    )
    _, no_caller = _run(missing, {}, _playbook(words, number))
    assert no_caller.requests == []

    judged = _common(
        document,
        _matches(
            {
                "p1": MatchFound(position_id=words.id, clause_ids=(ClauseId("c1"),)),
                "p2": NothingFound(position_id=number.id, searches=("position_pass",)),
            }
        ),
        _extraction(),
        _judged(words),
    )
    _, words_caller = _run(judged, {"words_text": [WORDS_REPLY]}, _playbook(words, number))
    assert [request.step for request in words_caller.requests] == ["words_text"]

    vague = _common(
        document,
        _matches(
            {
                "p1": NothingFound(position_id=words.id, searches=("position_pass",)),
                "p2": MatchFound(position_id=number.id, clause_ids=(ClauseId("c1"),)),
            }
        ),
        _extraction(
            dataclasses.replace(
                _vague_value(number),
                evidence=Evidence(
                    clause_id=ClauseId("c1"),
                    sentence_ids=(SentenceId("c1.s1"),),
                    quote=WHOLE,
                    placed=True,
                ),
            )
        ),
        JudgeOutcome(judged=(), failed_positions=(), dropped_ids=0),
    )
    _, vague_caller = _run(vague, {"vague_text": [VAGUE_REPLY]}, _playbook(words, number))
    assert [request.step for request in vague_caller.requests] == ["vague_text"]


NAME_TEXT = "Jane Smith pays within 30 days."
NAME_SPAN = Span(start=0, end=len("Jane Smith"))


def _name_entity() -> PlaceholderEntity:
    return PlaceholderEntity(
        id="e1",
        kind=PlaceholderKind.PERSON,
        number=1,
        spans=(NAME_SPAN,),
    )


def _name_case(words: Position) -> dict[str, object]:
    """A review whose clause holds one person's name, placed as Person 1."""

    whole = Span(start=0, end=len(NAME_TEXT))
    token = replace_known_names("Jane Smith", (_name_entity(),), NAME_TEXT).text
    sent = f"{token} pays within 30 days."
    placeholder = PlaceholderText(
        text=sent,
        entities=(_name_entity(),),
        segments=(
            Segment(
                kind=SegmentKind.ENTITY,
                sent=Span(start=0, end=len(token)),
                original=NAME_SPAN,
                entity_id="e1",
            ),
            Segment(
                kind=SegmentKind.COPY,
                sent=Span(start=len(token), end=len(sent)),
                original=Span(start=NAME_SPAN.end, end=len(NAME_TEXT)),
                entity_id=None,
            ),
        ),
    )
    clause = Clause(
        id=ClauseId("c1"),
        number="1",
        heading=None,
        level=1,
        parent_id=None,
        span=whole,
        numbering_source="test",
        sentences=(Sentence(id=SentenceId("c1.s1"), span=whole),),
    )
    sent_record = SentTextRecord(
        text=sent,
        to_placeholder=tuple(range(len(sent))),
        to_placeholder_end=tuple(range(1, len(sent) + 1)),
    )
    judged = JudgeOutcome(
        judged=(
            JudgedLevel(
                position_id=words.id,
                clause_id=ClauseId("c1"),
                evidence=Evidence(
                    clause_id=ClauseId("c1"),
                    sentence_ids=(SentenceId("c1.s1"),),
                    quote=whole,
                    placed=True,
                ),
                level=Level.ACCEPTABLE,
            ),
        ),
        failed_positions=(),
        dropped_ids=0,
    )
    return {
        "read": _document(NAME_TEXT),
        "split": (clause,),
        "links": _link_map(),
        "anonymise": placeholder,
        "sent_text": sent_record,
        "match": _matches(
            {
                "p1": MatchFound(position_id=words.id, clause_ids=(ClauseId("c1"),)),
                "p2": NothingFound(position_id=PositionId("p2"), searches=("position_pass",)),
            }
        ),
        "extract": _extraction(),
        "judge": judged,
    }


def test_the_quote_sent_to_the_ai_holds_no_name() -> None:
    words = _words_position()
    playbook = _playbook(words, _number_position())
    _, caller = _run(_name_case(words), {"words_text": [WORDS_REPLY]}, playbook)
    sent = "\n".join(message.text for request in caller.requests for message in request.messages)
    token = replace_known_names("Jane Smith", (_name_entity(),), NAME_TEXT).text
    assert "Jane Smith" not in sent
    assert token in sent


def test_an_empty_quote_makes_no_ai_call() -> None:
    words = _words_position()
    number = _number_position()
    outputs = _common(
        _document(),
        _matches(
            {
                "p1": NothingFound(position_id=words.id, searches=("position_pass",)),
                "p2": MatchFound(position_id=number.id, clause_ids=(ClauseId("c1"),)),
            }
        ),
        _extraction(_vague_value(number)),
        JudgeOutcome(judged=(), failed_positions=(), dropped_ids=0),
    )
    panels, caller = _run(outputs, {"vague_text": [VAGUE_REPLY]}, _playbook(words, number))
    assert caller.requests == []
    panel = next(item for item in panels if item.position_id == number.id)
    questions = [item for item in panel.parts if item.part is PanelPart.QUESTION]
    assert [item.text for item in questions] == [
        "Question to ask: “Can you give a number in place of ‘reasonable’?”"
    ]
    assert questions[0].written_by is WrittenBy.CODE


def _unnumbered_outputs(heading: str | None) -> dict[str, object]:
    words = _words_position()
    number = _number_position()
    outputs = _common(
        _document(),
        _matches(
            {
                "p1": MatchFound(position_id=words.id, clause_ids=(ClauseId("c1"),)),
                "p2": MatchFound(position_id=number.id, clause_ids=(ClauseId("c1"),)),
            }
        ),
        _extraction(_vague_value(number)),
        _judged(words),
    )
    outputs["split"] = (dataclasses.replace(_clause(), number=None, heading=heading),)
    return outputs


def test_text_step_builds_a_panel_for_an_unnumbered_clause() -> None:
    words = _words_position()
    number = _number_position()
    replies = {"words_text": [WORDS_REPLY], "vague_text": [VAGUE_REPLY]}
    panels, _ = _run(_unnumbered_outputs("Payment"), replies, _playbook(words, number))
    assert {panel.position_id for panel in panels} == {words.id, number.id}
    texts = [
        item.text
        for panel in panels
        for item in panel.parts
        if item.part is PanelPart.WHAT_TO_CHECK
    ]
    assert any("the clause headed ‘Payment’" in text for text in texts)


def test_text_step_writes_this_clause_for_an_unnumbered_clause_without_heading() -> None:
    words = _words_position()
    number = _number_position()
    replies = {"words_text": [WORDS_REPLY], "vague_text": [VAGUE_REPLY]}
    panels, _ = _run(_unnumbered_outputs(None), replies, _playbook(words, number))
    assert {panel.position_id for panel in panels} == {words.id, number.id}
    texts = [
        item.text
        for panel in panels
        for item in panel.parts
        if item.part is PanelPart.WHAT_TO_CHECK
    ]
    assert any("this clause" in text for text in texts)
    assert all("headed" not in text for text in texts)


NOTE = "The thirty day term protects our cash flow."


def _run_noted(
    outputs: Mapping[str, object],
    replies: Mapping[str, Sequence[str]],
    playbook: Playbook,
    *,
    notes: Mapping[str, str] | None,
    detector: FakePiiDetector | None = None,
) -> tuple[tuple[PositionPanel, ...], RecordingCaller]:
    """Run the text step with the notes of one run, as Send and Re-run save them."""

    caller = RecordingCaller(replies)
    raw: dict[RawKind, tuple[bytes, ...]] = {RawKind.PLAYBOOK_SNAPSHOT: (encode(playbook),)}
    if notes is not None:
        raw[RawKind.WHY_NOTES] = (encode(dict(notes)),)
    result = text_step(detector=detector or FakePiiDetector({})).run(
        StepCall(
            review_id=REVIEW,
            raw=raw,
            outputs=outputs,
            ai=caller,
            cancel=never_cancelled,
            settings=CallSettings(model="m1", privacy_mode=PrivacyMode.ON),
        )
    )
    assert isinstance(result, tuple)
    return result, caller


def _sent_text(caller: RecordingCaller) -> str:
    return "\n".join(message.text for request in caller.requests for message in request.messages)


def _words_case(words: Position, number: Position) -> dict[str, object]:
    return _common(
        _document(),
        _matches(
            {
                "p1": MatchFound(position_id=words.id, clause_ids=(ClauseId("c1"),)),
                "p2": MatchFound(position_id=number.id, clause_ids=(ClauseId("c1"),)),
            }
        ),
        _extraction(_vague_value(number)),
        _judged(words),
    )


def test_no_notes_sends_words_text_v1_with_no_note() -> None:
    words, number = _words_position(), _number_position()
    replies = {"words_text": [WORDS_REPLY], "vague_text": [VAGUE_REPLY]}
    _, caller = _run_noted(
        _words_case(words, number), replies, _playbook(words, number), notes=None
    )
    assert [request.prompt_id for request in caller.requests] == ["words_text_v1"]
    assert NOTE not in _sent_text(caller)


def test_a_switch_off_run_with_an_empty_map_sends_what_v1_sends() -> None:
    words, number = _words_position(), _number_position()
    replies = {"words_text": [WORDS_REPLY], "vague_text": [VAGUE_REPLY]}
    _, without = _run_noted(
        _words_case(words, number), replies, _playbook(words, number), notes=None
    )
    _, empty = _run_noted(_words_case(words, number), replies, _playbook(words, number), notes={})
    assert [request.messages for request in empty.requests] == [
        request.messages for request in without.requests
    ]


def test_a_note_goes_only_to_the_reason_request_as_words_text_v2() -> None:
    words, number = _words_position(), _number_position()
    replies = {"words_text": [WORDS_REPLY], "vague_text": [VAGUE_REPLY]}
    _, caller = _run_noted(
        _words_case(words, number),
        replies,
        _playbook(words, number),
        notes={"p1": NOTE, "p2": NOTE},
    )
    prompts = {request.prompt_id: request for request in caller.requests}
    assert set(prompts) == {"words_text_v2"}
    assert NOTE in "\n".join(message.text for message in prompts["words_text_v2"].messages)


def test_a_known_name_in_a_note_goes_as_its_placeholder() -> None:
    words = _words_position()
    playbook = _playbook(words, _number_position())
    note = "Jane Smith wants the thirty day term."
    _, caller = _run_noted(
        _name_case(words),
        {"words_text": [WORDS_REPLY]},
        playbook,
        notes={"p1": note},
    )
    sent = _sent_text(caller)
    token = replace_known_names("Jane Smith", (_name_entity(),), NAME_TEXT).text
    assert "Jane Smith" not in sent
    assert "wants the thirty day term" in sent
    assert token in sent
    assert [request.prompt_id for request in caller.requests if "words" in request.step] == [
        "words_text_v2"
    ]


def test_a_note_with_a_new_personal_item_is_not_sent() -> None:
    words, number = _words_position(), _number_position()
    item = PiiSuggestion(
        span=Span(start=0, end=len("Mr Brown")),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    note = "Mr Brown wants the thirty day term."
    _, caller = _run_noted(
        _words_case(words, number),
        {"words_text": [WORDS_REPLY], "vague_text": [VAGUE_REPLY]},
        _playbook(words, number),
        notes={"p1": note},
        detector=FakePiiDetector({note: (item,)}),
    )
    assert "Mr Brown" not in _sent_text(caller)
    assert note not in _sent_text(caller)
    assert [request.prompt_id for request in caller.requests] == ["words_text_v1"]


def test_a_vague_value_gets_no_note() -> None:
    words, number = _words_position(), _number_position()
    vague = _common(
        _document(),
        _matches(
            {
                "p1": NothingFound(position_id=words.id, searches=("position_pass",)),
                "p2": MatchFound(position_id=number.id, clause_ids=(ClauseId("c1"),)),
            }
        ),
        _extraction(
            dataclasses.replace(
                _vague_value(number),
                evidence=Evidence(
                    clause_id=ClauseId("c1"),
                    sentence_ids=(SentenceId("c1.s1"),),
                    quote=WHOLE,
                    placed=True,
                ),
            )
        ),
        JudgeOutcome(judged=(), failed_positions=(), dropped_ids=0),
    )
    _, caller = _run_noted(
        vague,
        {"vague_text": [VAGUE_REPLY]},
        _playbook(words, number),
        notes={"p2": NOTE},
    )
    assert [request.prompt_id for request in caller.requests] == ["vague_text_v1"]
    assert NOTE not in _sent_text(caller)


def test_labels_are_equal_with_and_without_notes() -> None:
    words, number = _words_position(), _number_position()
    replies = {"words_text": [WORDS_REPLY], "vague_text": [VAGUE_REPLY]}
    playbook = _playbook(words, number)
    without, _ = _run_noted(_words_case(words, number), replies, playbook, notes=None)
    with_notes, _ = _run_noted(
        _words_case(words, number), replies, playbook, notes={"p1": NOTE, "p2": NOTE}
    )
    assert with_notes == without
