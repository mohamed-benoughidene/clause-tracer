"""The rewrite of one clause (S11-M3-T6)."""

import dataclasses
from decimal import Decimal
from pathlib import Path

import pytest

import clause_tracer.ingest
from clause_tracer.checking.sent_text import build_sent_text
from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli.rewrite import (
    NotAllowed,
    NotRewritable,
    SuggestionSaved,
    _as_in_contract,
    rewrite_with_ai,
)
from clause_tracer.cli.rewrite_gate import GateNeedsConfirmation
from clause_tracer.cli.runner import RunDeps
from clause_tracer.cli.tests.steps_for_tests import make_deps, make_row, never_cancelled
from clause_tracer.core import (
    CallInputs,
    ClauseId,
    Direction,
    Document,
    FakePiiDetector,
    HiddenReason,
    HiddenText,
    InMemoryReviewStore,
    Level,
    MatchFound,
    MatchOutcome,
    NumberRule,
    PiiDetector,
    PiiSource,
    PiiSuggestion,
    PlaceholderKind,
    Playbook,
    PlaybookId,
    Position,
    PositionId,
    PositionMatch,
    PositionType,
    ReviewId,
    SentTextRecord,
    Span,
    SuggestionFlag,
    SuggestionState,
    Unit,
    WordsRule,
    WrittenBy,
)
from clause_tracer.ingest import read_pasted_text, split_clauses
from clause_tracer.links import map_links
from clause_tracer.privacy import PrivacyInput, anonymise, find_personal_data, group_entities

SAMPLE = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
REVIEW = "r1"
CLAUSE = ClauseId("5.4")
CLAUSE_2_1 = ClauseId("2.1")
P = PositionId("p")
W = PositionId("w")
GOOD = '{"edits":[{"old":"60 days","new":"30 days"}]}'
BROKEN = "nope"
EXTRACT = (
    '{"values":[{"clause_id":"5.4","sentence_ids":["5.4.s1"],"quote":"within 30 days",'
    '"raw_value":"30 days","unit_as_written":null,"start_point_as_written":null,'
    '"answer":null,"condition_quote":null,"vague":false,"amount_text":null,'
    '"total_text":null}]}'
)
JUDGE = (
    '{"items":[{"clause_id":"5.4","sentence_ids":["5.4.s1"],'
    '"quote":"within 30 days","level":"acceptable"}]}'
)


def _number_position() -> Position:
    return Position(
        id=P,
        topic="Payment terms",
        type=PositionType.NUMBER,
        rule=NumberRule(
            unit=Unit.DAYS,
            direction=Direction.LOWER_IS_BETTER,
            preferred_limit=Decimal(30),
            acceptable_limit=Decimal(45),
        ),
        missing_level=Level.UNSURE,
        why_note=None,
    )


def _words_position() -> Position:
    return Position(
        id=W,
        topic="Notice",
        type=PositionType.WORDS,
        rule=WordsRule(preferred="a", acceptable="b", walk_away="c"),
        missing_level=Level.UNSURE,
        why_note=None,
    )


def _playbook() -> Playbook:
    return Playbook(
        id=PlaybookId("pb-1"),
        schema_version=1,
        name="Rewrite",
        side="service provider",
        customer_id=None,
        positions=(_number_position(), _words_position()),
        starter=False,
    )


def _document() -> Document:
    return read_pasted_text(SAMPLE.read_text(encoding="utf-8"))


def _outputs(
    document: Document | None = None,
) -> dict[str, object]:
    document = document or _document()
    clauses = split_clauses(document)
    link_map = map_links(document, clauses)
    findings = find_personal_data(
        PrivacyInput(document=document, clauses=clauses, parties=(), terms=link_map.terms),
        FakePiiDetector({}),
        frozenset(),
    )
    entities = group_entities(document, findings)
    placeholder = anonymise(document, entities)
    sent = build_sent_text(placeholder, document.hidden, document.furniture)
    return {
        "read": document,
        "split": clauses,
        "links": link_map,
        "anonymise": placeholder,
        "sent_text": SentTextRecord(
            text=sent.text,
            to_placeholder=sent.to_placeholder,
            to_placeholder_end=sent.to_placeholder_end,
        ),
    }


def _matches(*clause_ids: ClauseId) -> MatchOutcome:
    return MatchOutcome(
        matches=(
            PositionMatch(position_id=P, result=MatchFound(position_id=P, clause_ids=clause_ids)),
            PositionMatch(position_id=W, result=MatchFound(position_id=W, clause_ids=clause_ids)),
        ),
        governing_law=(),
        dropped_ids=0,
    )


def _store() -> InMemoryReviewStore:
    store = InMemoryReviewStore()
    store.create_review(make_row(REVIEW))
    return store


def _rewrite(
    replies: dict[str, list[str]],
    *,
    store: InMemoryReviewStore | None = None,
    deps: RunDeps | None = None,
    outputs: dict[str, object] | None = None,
    clause_id: ClauseId = CLAUSE,
    instruction: str | None = None,
    levels: dict[PositionId, Level] | None = None,
    detector: PiiDetector | None = None,
) -> tuple[SuggestionSaved | NotAllowed | GateNeedsConfirmation, ScriptedAi, InMemoryReviewStore]:
    store = store or _store()
    ai = ScriptedAi(replies)
    run_deps = (
        dataclasses.replace(deps, ai_client=ai)
        if deps is not None
        else make_deps(store, ai_client=ai)
    )
    result = rewrite_with_ai(
        review_id=ReviewId(REVIEW),
        clause_id=clause_id,
        instruction=instruction,
        outputs=outputs or _outputs(),
        playbook=_playbook(),
        matches=_matches(clause_id),
        levels=levels if levels is not None else {P: Level.ACCEPTABLE, W: Level.WALK_AWAY},
        parties=(),
        deps=run_deps,
        detector=detector or FakePiiDetector({}),
        cancel=never_cancelled,
    )
    return result, ai, store


def test_a_good_rewrite_is_saved_checked() -> None:
    result, _ai, store = _rewrite({"rewrite": [GOOD], "extract": [EXTRACT], "judge": [JUDGE]})
    assert isinstance(result, SuggestionSaved)
    suggestion = result.suggestion
    assert suggestion.state is SuggestionState.CHECKED
    assert suggestion.after.written_by.value == "ai"
    assert "30 days" in suggestion.after.text
    assert "60 days" not in suggestion.after.text
    assert [item.position_id for item in suggestion.levels] == [P, W]
    assert store.load_suggestions(ReviewId(REVIEW)) == (suggestion,)


def test_the_saved_suggestion_loads_back() -> None:
    result, _ai, store = _rewrite({"rewrite": [GOOD], "extract": [EXTRACT], "judge": [JUDGE]})
    assert isinstance(result, SuggestionSaved)
    loaded = store.load_suggestions(ReviewId(REVIEW))
    assert loaded == (result.suggestion,)


def test_a_failed_edit_twice_is_saved_unsure() -> None:
    refused = '{"edits":[{"old":"90 days","new":"30 days"}]}'
    result, _ai, _store = _rewrite({"rewrite": [refused, refused]})
    assert isinstance(result, SuggestionSaved)
    assert result.suggestion.state is SuggestionState.UNSURE
    assert result.suggestion.flags == (SuggestionFlag.EDIT_NOT_APPLIED,)


def test_a_failed_scan_twice_is_saved_unsure() -> None:
    scan = '{"edits":[{"old":"60 days","new":"45 days"}]}'
    result, _ai, _store = _rewrite({"rewrite": [scan, scan]})
    assert isinstance(result, SuggestionSaved)
    assert result.suggestion.state is SuggestionState.UNSURE
    assert result.suggestion.flags == (SuggestionFlag.SCAN_FAILED,)


def test_a_dropped_reference_is_saved_unsure() -> None:
    remove = '{"edits":[{"old":" under clause 12","new":""}]}'
    result, _ai, _store = _rewrite(
        {"rewrite": [remove], "extract": ['{"values":[]}'], "judge": ['{"items":[]}']},
        clause_id=CLAUSE_2_1,
        instruction="Remove the reference.",
        levels={},
    )
    assert isinstance(result, SuggestionSaved)
    assert result.suggestion.state is SuggestionState.UNSURE
    assert result.suggestion.flags == (SuggestionFlag.REFERENCE_DROPPED,)


def test_a_clause_with_hidden_text_is_not_rewritable() -> None:
    document = _document()
    clause = next(item for item in split_clauses(document) if item.id == CLAUSE)
    hidden = HiddenText(
        span=Span(start=clause.span.start, end=clause.span.start + 3),
        reason=HiddenReason.TINY_FONT,
        boxes=(),
    )
    document = dataclasses.replace(document, hidden=(hidden,))
    result, ai, store = _rewrite({"rewrite": [GOOD]}, outputs=_outputs(document))
    assert result == NotAllowed(reason=NotRewritable.HIDDEN_TEXT)
    assert ai.requests == []
    assert store.load_suggestions(ReviewId(REVIEW)) == ()


def test_nothing_to_aim_at() -> None:
    result, ai, _store = _rewrite({}, levels={P: Level.PREFERRED, W: Level.PREFERRED})
    assert result == NotAllowed(reason=NotRewritable.NOTHING_TO_AIM_AT)
    assert ai.requests == []


def test_an_instruction_alone_is_enough() -> None:
    result, ai, _store = _rewrite(
        {"rewrite": [GOOD], "extract": [EXTRACT], "judge": [JUDGE]},
        instruction="Shorten it.",
        levels={P: Level.PREFERRED, W: Level.PREFERRED},
    )
    assert isinstance(result, SuggestionSaved)
    assert [request.step for request in ai.requests].count("rewrite") == 1


def test_a_new_name_in_the_instruction_stops_before_any_call() -> None:
    instruction = "Ask Zorblax."
    start = instruction.index("Zorblax")
    planted = PiiSuggestion(
        span=Span(start=start, end=start + len("Zorblax")),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    result, ai, store = _rewrite(
        {"rewrite": [GOOD]},
        instruction=instruction,
        detector=FakePiiDetector({instruction: (planted,)}),
    )
    assert isinstance(result, GateNeedsConfirmation)
    assert ai.requests == []
    assert store.load_suggestions(ReviewId(REVIEW)) == ()


class SecondCallDetector:
    """A detector that finds the planted item only on its second call (the gate)."""

    def __init__(self, planted: PiiSuggestion) -> None:
        self._planted = planted
        self.calls: list[str] = []

    def find(self, text: str) -> tuple[PiiSuggestion, ...]:
        self.calls.append(text)
        return (self._planted,) if len(self.calls) == 2 else ()


def test_a_new_name_in_the_new_wording_is_saved_not_rechecked() -> None:
    document = _document()
    clause = next(item for item in split_clauses(document) if item.id == CLAUSE)
    restored = document.text[clause.span.start : clause.span.end]
    start = restored.index("Invoices")
    planted = PiiSuggestion(
        span=Span(start=start, end=start + len("Invoices")),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    detector = SecondCallDetector(planted)
    result, ai, _store = _rewrite({"rewrite": [GOOD]}, detector=detector)
    assert isinstance(result, SuggestionSaved)
    assert result.suggestion.state is SuggestionState.NOT_RECHECKED
    assert result.suggestion.levels == ()
    assert [request.step for request in ai.requests] == ["rewrite"]


def test_the_saved_instruction_is_the_text_as_typed() -> None:
    instruction = "Use Brightline Studio Ltd as the name in this clause."
    result, _ai, _store = _rewrite(
        {"rewrite": [GOOD], "extract": [EXTRACT], "judge": [JUDGE]},
        instruction=instruction,
    )
    assert isinstance(result, SuggestionSaved)
    saved = result.suggestion.instruction
    assert saved is not None
    assert saved.text == instruction
    assert saved.written_by is WrittenBy.USER


def test_a_second_suggestion_replaces_the_first() -> None:
    store = _store()
    shared = make_deps(store, ai_client=ScriptedAi({}))
    _rewrite(
        {"rewrite": [GOOD], "extract": [EXTRACT], "judge": [JUDGE]},
        store=store,
        deps=shared,
    )
    second, _ai, returned = _rewrite(
        {"rewrite": [BROKEN, BROKEN]},
        store=store,
        deps=shared,
        instruction="Make it shorter.",
    )
    assert isinstance(second, SuggestionSaved)
    loaded = store.load_suggestions(ReviewId(REVIEW))
    assert len(loaded) == 1
    assert loaded[0] == second.suggestion
    assert loaded[0].state is SuggestionState.UNSURE


def test_the_rewrite_request_is_not_the_review_request() -> None:
    _result, ai, _store = _rewrite({"rewrite": [GOOD], "extract": [EXTRACT], "judge": [JUDGE]})
    rewrite_requests = [request for request in ai.requests if request.step == "rewrite"]
    assert len(rewrite_requests) == 1
    inputs = rewrite_requests[0].inputs
    assert isinstance(inputs, CallInputs)
    assert inputs.call_key == "rewrite__5.4"


@pytest.mark.parametrize(
    ("printed", "raw", "typed", "expected"),
    [
        # The printed number is lost only when the typed text starts with its digits.
        (
            "1",
            "1 The Client pays within 14 days.\n",
            "14 days from the invoice.",
            "1 14 days from the invoice.\n",
        ),
        ("4.1", "4.1 The Client pays fees.\n", "4.15% of fees.", "4.1 4.15% of fees.\n"),
        ("4", "4. The Client pays fees.\n", "4.5% of fees.", "4. 4.5% of fees.\n"),
        (
            "1",
            "1. The Client pays.\n",
            "1 month after the invoice.",
            "1. 1 month after the invoice.\n",
        ),
        # A number the user typed is kept, not doubled.
        (
            "1",
            "1 The Client pays within 14 days.\n",
            "1 The Client pays within 14 days.",
            "1 The Client pays within 14 days.\n",
        ),
        (
            "1",
            "1. The Client pays.\n",
            "1. The Client pays within 7 days.",
            "1. The Client pays within 7 days.\n",
        ),
    ],
)
def test_the_printed_number_is_added_unless_the_typed_text_has_it(
    printed: str, raw: str, typed: str, expected: str
) -> None:
    document = read_pasted_text(raw)
    clause = dataclasses.replace(split_clauses(document)[0], number=printed)

    assert _as_in_contract(clause, document, typed) == expected


def test_a_regenerate_asks_the_writing_call_again() -> None:
    # The same request twice: the second one is a new wording, so the AI is asked (S12D-M4-T5).
    shared = _store()
    deps = make_deps(shared, ai_client=ScriptedAi({}))
    first, _ai, _saved = _rewrite(
        {"rewrite": [GOOD], "extract": [EXTRACT], "judge": [JUDGE]}, store=shared, deps=deps
    )
    second, ai, _saved = _rewrite(
        {"rewrite": [GOOD], "extract": [EXTRACT], "judge": [JUDGE]}, store=shared, deps=deps
    )
    assert isinstance(first, SuggestionSaved)
    assert isinstance(second, SuggestionSaved)
    assert [request.step for request in ai.requests].count("rewrite") == 1


def test_a_recheck_of_the_same_wording_asks_no_call_again() -> None:
    # The check calls of a re-check still reuse a finished call (S12D-M4-T5).
    shared = _store()
    deps = make_deps(shared, ai_client=ScriptedAi({}))
    _rewrite({"rewrite": [GOOD], "extract": [EXTRACT], "judge": [JUDGE]}, store=shared, deps=deps)
    _second, ai, _saved = _rewrite(
        {"rewrite": [GOOD], "extract": [EXTRACT], "judge": [JUDGE]}, store=shared, deps=deps
    )
    assert [request.step for request in ai.requests if request.step != "rewrite"] == []
