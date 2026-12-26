"""The AI writes a new clause for a missing position (12d-M3-T3, on saved replies)."""

import dataclasses
from decimal import Decimal
from pathlib import Path

import clause_tracer.ingest
from clause_tracer.checking.sent_text import build_sent_text
from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli.new_clause import NewClauseSaved, write_new_clause
from clause_tracer.cli.rewrite import NotAllowed, NotRewritable
from clause_tracer.cli.rewrite_gate import GateNeedsConfirmation
from clause_tracer.cli.runner import RunDeps
from clause_tracer.cli.tests.steps_for_tests import make_deps, make_row, never_cancelled
from clause_tracer.core import (
    ClauseId,
    Direction,
    Document,
    FakePiiDetector,
    InMemoryReviewStore,
    Level,
    MatchFound,
    MatchOutcome,
    NothingFound,
    NumberRule,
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
    YesNoRule,
)
from clause_tracer.ingest import read_pasted_text, split_clauses
from clause_tracer.links import map_links
from clause_tracer.privacy import PrivacyInput, anonymise, find_personal_data, group_entities

SAMPLE = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
REVIEW = "r1"
P = PositionId("p")
W = PositionId("w")
Y = PositionId("y")
NUMBER_GOOD = '{"text":"Payment is due within 30 days of the invoice."}'
WORDS_GOOD = '{"text":"Notice is given in writing."}'
NUMBER_99 = '{"text":"Payment is due within 99 days of the invoice."}'
NUMBER_98 = '{"text":"Payment is due within 98 days of the invoice."}'
CLAUSE_NUMBER = '{"text":"5.4 Payment is due within 30 days."}'
TWO_CLAUSES = '{"text":"Payment is due within 30 days.\\n2.1 Notice is given in writing."}'
BROKEN = "nope"
EXTRACT = (
    '{"values":[{"clause_id":"1","sentence_ids":["1.s1"],"quote":"within 30 days",'
    '"raw_value":"30 days","unit_as_written":null,"start_point_as_written":null,'
    '"answer":null,"condition_quote":null,"vague":false,"amount_text":null,'
    '"total_text":null}]}'
)
JUDGE = (
    '{"items":[{"clause_id":"1","sentence_ids":["1.s1"],'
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
        rule=WordsRule(preferred="written notice", acceptable="b", walk_away="c"),
        missing_level=Level.UNSURE,
        why_note=None,
    )


def _yes_no_position() -> Position:
    return Position(
        id=Y,
        topic="Insurance",
        type=PositionType.YES_NO,
        rule=YesNoRule(
            question="Is insurance required?",
            yes_level=Level.ACCEPTABLE,
            no_level=Level.WALK_AWAY,
        ),
        missing_level=Level.WALK_AWAY,
        why_note=None,
    )


def _playbook() -> Playbook:
    return Playbook(
        id=PlaybookId("pb-1"),
        schema_version=1,
        name="New clause",
        side="service provider",
        customer_id=None,
        positions=(_number_position(), _words_position(), _yes_no_position()),
        starter=False,
    )


def _outputs() -> dict[str, object]:
    document: Document = read_pasted_text(SAMPLE.read_text(encoding="utf-8"))
    clauses = split_clauses(document)
    link_map = map_links(document, clauses)
    findings = find_personal_data(
        PrivacyInput(document=document, clauses=clauses, parties=(), terms=link_map.terms),
        FakePiiDetector({}),
        frozenset(),
    )
    placeholder = anonymise(document, group_entities(document, findings))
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


def _matches(*missing: PositionId, found: tuple[PositionId, ...] = ()) -> MatchOutcome:
    items = [
        PositionMatch(
            position_id=item, result=NothingFound(position_id=item, searches=("position_pass",))
        )
        for item in missing
    ]
    items.extend(
        PositionMatch(
            position_id=item,
            result=MatchFound(position_id=item, clause_ids=(ClauseId("1"),)),
        )
        for item in found
    )
    return MatchOutcome(matches=tuple(items), governing_law=(), dropped_ids=0)


def _store() -> InMemoryReviewStore:
    store = InMemoryReviewStore()
    store.create_review(make_row(REVIEW))
    return store


def _write(
    replies: dict[str, list[str]],
    *,
    position: PositionId = P,
    matches: MatchOutcome | None = None,
    instruction: str | None = None,
    detector: FakePiiDetector | None = None,
    store: InMemoryReviewStore | None = None,
) -> tuple[NewClauseSaved | NotAllowed | GateNeedsConfirmation, ScriptedAi, InMemoryReviewStore]:
    store = store or _store()
    ai = ScriptedAi(replies)
    deps: RunDeps = dataclasses.replace(make_deps(store, ai_client=ai))
    result = write_new_clause(
        review_id=ReviewId(REVIEW),
        position_id=position,
        instruction=instruction,
        outputs=_outputs(),
        playbook=_playbook(),
        matches=matches if matches is not None else _matches(P, W, Y),
        levels={},
        parties=(),
        deps=deps,
        detector=detector or FakePiiDetector({}),
        cancel=never_cancelled,
    )
    return result, ai, store


def test_a_number_position_gets_a_saved_clause() -> None:
    result, ai, store = _write(
        {"new_clause": [NUMBER_GOOD], "extract": [EXTRACT], "judge": [JUDGE]}
    )
    assert isinstance(result, NewClauseSaved)
    assert result.clause.state is SuggestionState.CHECKED
    assert result.clause.position_id == P
    assert result.clause.after.written_by.value == "ai"
    assert [request.prompt_id for request in ai.requests if request.step == "new_clause"] == [
        "new_clause_v1"
    ]
    assert store.load_new_clauses(ReviewId(REVIEW)) == (result.clause,)


def test_a_words_position_gets_a_clause() -> None:
    result, _ai, _store = _write(
        {"new_clause": [WORDS_GOOD], "extract": [EXTRACT], "judge": [JUDGE]}, position=W
    )
    assert isinstance(result, NewClauseSaved)
    assert result.clause.position_id == W
    assert result.clause.state is not SuggestionState.NOT_RECHECKED


def test_a_yes_no_position_with_an_instruction_gets_a_clause() -> None:
    result, _ai, _store = _write(
        {"new_clause": [WORDS_GOOD], "extract": [EXTRACT], "judge": [JUDGE]},
        position=Y,
        instruction="Require insurance of 2 million.",
        matches=_matches(Y),
    )
    assert isinstance(result, NewClauseSaved)
    assert result.clause.instruction is not None


def test_a_number_nobody_gave_is_tried_again_then_unsure() -> None:
    result, ai, _store = _write({"new_clause": [NUMBER_99, NUMBER_98]})
    assert isinstance(result, NewClauseSaved)
    assert result.clause.state is SuggestionState.UNSURE
    assert result.clause.flags == (SuggestionFlag.SCAN_FAILED,)
    keys = [
        request.inputs.call_key  # type: ignore[attr-defined]
        for request in ai.requests
        if request.step == "new_clause"
    ]
    assert keys == ["new_clause__p", "new_clause__p"]


def test_a_clause_number_makes_it_unsure_with_one_call() -> None:
    result, ai, _store = _write({"new_clause": [CLAUSE_NUMBER]})
    assert isinstance(result, NewClauseSaved)
    assert result.clause.state is SuggestionState.UNSURE
    assert result.clause.flags == (SuggestionFlag.REFERENCE_UNKNOWN,)
    assert len([request for request in ai.requests if request.step == "new_clause"]) == 1


def test_a_text_that_reads_as_two_clauses_is_unsure() -> None:
    result, ai, _store = _write({"new_clause": [TWO_CLAUSES]})
    assert isinstance(result, NewClauseSaved)
    assert result.clause.state is SuggestionState.UNSURE
    assert result.clause.flags == (SuggestionFlag.CLAUSES_CHANGED,)
    assert len([request for request in ai.requests if request.step == "new_clause"]) == 1


def test_an_unreadable_reply_twice_is_unsure() -> None:
    result, _ai, _store = _write({"new_clause": [BROKEN, BROKEN]})
    assert isinstance(result, NewClauseSaved)
    assert result.clause.state is SuggestionState.UNSURE
    assert result.clause.flags == (SuggestionFlag.EDIT_NOT_APPLIED,)


def test_a_new_name_in_the_instruction_stops_before_any_call() -> None:
    instruction = "Ask Zorblax."
    start = instruction.index("Zorblax")
    planted = PiiSuggestion(
        span=Span(start=start, end=start + len("Zorblax")),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    result, ai, store = _write(
        {"new_clause": [NUMBER_GOOD]},
        instruction=instruction,
        detector=FakePiiDetector({instruction: (planted,)}),
    )
    assert isinstance(result, GateNeedsConfirmation)
    assert ai.requests == []
    assert store.load_new_clauses(ReviewId(REVIEW)) == ()


def test_a_position_that_was_found_is_refused_with_no_call() -> None:
    result, ai, store = _write(
        {"new_clause": [NUMBER_GOOD]},
        matches=_matches(W, Y, found=(P,)),
    )
    assert result == NotAllowed(reason=NotRewritable.NOT_MISSING_NOW)
    assert ai.requests == []
    assert store.load_new_clauses(ReviewId(REVIEW)) == ()


def test_a_position_with_nothing_to_aim_at_is_refused_with_no_call() -> None:
    result, ai, _store = _write(
        {"new_clause": [NUMBER_GOOD]},
        position=Y,
        matches=_matches(Y),
    )
    assert result == NotAllowed(reason=NotRewritable.NOTHING_TO_AIM_AT)
    assert ai.requests == []
