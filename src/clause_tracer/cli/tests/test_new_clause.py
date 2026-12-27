"""The AI writes a new clause for a missing position (12d-M3-T3, on saved replies)."""

import dataclasses
import re
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

import clause_tracer.ingest
from clause_tracer.checking.sent_text import build_sent_text
from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli.new_clause import (
    NewClauseSaved,
    edit_new_clause,
    recheck_new_clauses,
    write_new_clause,
)
from clause_tracer.cli.rewrite import NotAllowed, NotRewritable
from clause_tracer.cli.rewrite_gate import GateNeedsConfirmation
from clause_tracer.cli.runner import RunDeps
from clause_tracer.cli.tests.steps_for_tests import make_deps, make_row, never_cancelled
from clause_tracer.core import (
    CallFailed,
    ClauseId,
    Direction,
    Document,
    FakePiiDetector,
    InMemoryReviewStore,
    Level,
    MatchFound,
    MatchOutcome,
    NewClause,
    NothingFound,
    NumberRule,
    PiiSource,
    PiiSuggestion,
    PlaceholderKind,
    PlaceholderText,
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
    Wording,
    WordsRule,
    WrittenBy,
    YesNoRule,
)
from clause_tracer.ingest import read_pasted_text, split_clauses
from clause_tracer.links import map_links
from clause_tracer.privacy import PrivacyInput, anonymise, find_personal_data, group_entities
from clause_tracer.writing.new_clause import new_clause_slots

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


def test_an_unreadable_reply_twice_gives_nothing_usable_and_saves_nothing() -> None:
    result, _ai, store = _write({"new_clause": [BROKEN, BROKEN]})
    assert result == NotAllowed(reason=NotRewritable.NOTHING_USABLE)
    assert store.load_new_clauses(ReviewId(REVIEW)) == ()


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


def _edit(
    text: str,
    *,
    can_ask: bool,
    matches: MatchOutcome | None = None,
    store: InMemoryReviewStore | None = None,
    known: tuple[NewClause, ...] = (),
    detector: FakePiiDetector | None = None,
) -> tuple[NewClauseSaved | NotAllowed | GateNeedsConfirmation, ScriptedAi, InMemoryReviewStore]:
    store = store or _store()
    ai = ScriptedAi({"extract": [EXTRACT], "judge": [JUDGE]})
    deps: RunDeps = dataclasses.replace(make_deps(store, ai_client=ai))
    result = edit_new_clause(
        review_id=ReviewId(REVIEW),
        position_id=P,
        text=text,
        outputs=_outputs(),
        playbook=_playbook(),
        matches=matches if matches is not None else _matches(P, W, Y),
        parties=(),
        deps=deps,
        detector=detector or FakePiiDetector({}),
        cancel=never_cancelled,
        can_ask=can_ask,
        known=known,
    )
    return result, ai, store


def test_a_typed_clause_without_the_ai_is_saved_not_rechecked() -> None:
    result, ai, store = _edit("Payment is due within 30 days of the invoice.", can_ask=False)
    assert isinstance(result, NewClauseSaved)
    assert result.clause.state is SuggestionState.NOT_RECHECKED
    assert result.clause.after.written_by.value == "user"
    assert result.clause.level is None
    assert ai.requests == []
    assert store.load_new_clauses(ReviewId(REVIEW)) == (result.clause,)


def test_a_typed_clause_with_the_ai_is_checked_against_its_position() -> None:
    result, ai, _store = _edit("Payment is due within 30 days of the invoice.", can_ask=True)
    assert isinstance(result, NewClauseSaved)
    assert result.clause.state is SuggestionState.CHECKED
    assert result.clause.level is not None
    assert [request.step for request in ai.requests][:1] == ["extract"]


def test_a_typed_clause_number_is_unsure_with_no_call() -> None:
    result, ai, _store = _edit("5.4 Payment is due within 30 days.", can_ask=True)
    assert isinstance(result, NewClauseSaved)
    assert result.clause.state is SuggestionState.UNSURE
    assert result.clause.flags == (SuggestionFlag.REFERENCE_UNKNOWN,)
    assert ai.requests == []


def test_two_typed_clauses_are_unsure_with_no_call() -> None:
    result, ai, _store = _edit(
        "Payment is due within 30 days.\n2.1 Notice is given in writing.", can_ask=True
    )
    assert isinstance(result, NewClauseSaved)
    assert result.clause.flags == (SuggestionFlag.CLAUSES_CHANGED,)
    assert ai.requests == []


def test_a_typed_number_is_not_scanned_because_the_user_chose_it() -> None:
    result, ai, _store = _edit("Payment is due within 60 days.", can_ask=False)
    assert isinstance(result, NewClauseSaved)
    assert result.clause.state is SuggestionState.NOT_RECHECKED
    assert result.clause.flags == ()
    assert ai.requests == []


def test_a_typed_new_name_is_not_saved_until_confirmed() -> None:
    text = "Ask Zorblax to pay within 30 days."
    start = text.index("Zorblax")
    planted = PiiSuggestion(
        span=Span(start=start, end=start + len("Zorblax")),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    store = _store()
    ai = ScriptedAi({})
    deps: RunDeps = dataclasses.replace(make_deps(store, ai_client=ai))
    result = edit_new_clause(
        review_id=ReviewId(REVIEW),
        position_id=P,
        text=text,
        outputs=_outputs(),
        playbook=_playbook(),
        matches=_matches(P, W, Y),
        parties=(),
        deps=deps,
        detector=FakePiiDetector({text: (planted,)}),
        cancel=never_cancelled,
        can_ask=False,
    )
    assert isinstance(result, GateNeedsConfirmation)
    assert store.load_new_clauses(ReviewId(REVIEW)) == ()


def test_a_typed_clause_for_a_found_position_is_refused() -> None:
    result, ai, store = _edit(
        "Payment is due within 30 days.", can_ask=False, matches=_matches(W, Y, found=(P,))
    )
    assert result == NotAllowed(reason=NotRewritable.NOT_MISSING_NOW)
    assert ai.requests == []
    assert store.load_new_clauses(ReviewId(REVIEW)) == ()


def _saved(store: InMemoryReviewStore, state: SuggestionState = SuggestionState.CHECKED) -> None:
    store.save_new_clause(
        NewClause(
            review_id=ReviewId(REVIEW),
            position_id=P,
            schema_version=1,
            instruction=None,
            after=Wording(text="Payment is due within 30 days.", written_by=WrittenBy.AI),
            level=None if state is SuggestionState.NOT_RECHECKED else Level.ACCEPTABLE,
            state=state,
            flags=(),
            changed_at=datetime(2026, 12, 26, 9, 0, tzinfo=UTC),
        )
    )


def test_a_rerun_marks_a_clause_whose_position_is_found_now() -> None:
    store = _store()
    _saved(store)
    ai = ScriptedAi({})
    deps: RunDeps = dataclasses.replace(make_deps(store, ai_client=ai))
    count = recheck_new_clauses(
        review_id=ReviewId(REVIEW),
        playbook=_playbook(),
        matches=_matches(W, Y, found=(P,)),
        outputs=_outputs(),
        parties=(),
        deps=deps,
        detector=FakePiiDetector({}),
        cancel=never_cancelled,
    )
    assert count == 1
    (clause,) = store.load_new_clauses(ReviewId(REVIEW))
    assert clause.state is SuggestionState.UNSURE
    assert clause.flags == (SuggestionFlag.NOT_MISSING,)
    assert clause.level is None
    assert ai.requests == []


def test_a_rerun_rechecks_a_clause_whose_position_is_still_missing() -> None:
    store = _store()
    _saved(store, state=SuggestionState.NOT_RECHECKED)
    ai = ScriptedAi({"extract": [EXTRACT], "judge": [JUDGE]})
    deps: RunDeps = dataclasses.replace(make_deps(store, ai_client=ai))
    recheck_new_clauses(
        review_id=ReviewId(REVIEW),
        playbook=_playbook(),
        matches=_matches(P, W, Y),
        outputs=_outputs(),
        parties=(),
        deps=deps,
        detector=FakePiiDetector({}),
        cancel=never_cancelled,
    )
    (clause,) = store.load_new_clauses(ReviewId(REVIEW))
    assert clause.state is SuggestionState.CHECKED
    assert clause.level is not None
    assert ai.requests


def _clause(
    text: str,
    state: SuggestionState,
    flags: tuple[SuggestionFlag, ...] = (),
    position: PositionId = P,
) -> NewClause:
    return NewClause(
        review_id=ReviewId(REVIEW),
        position_id=position,
        schema_version=1,
        instruction=None,
        after=Wording(text=text, written_by=WrittenBy.AI),
        level=Level.ACCEPTABLE if state is SuggestionState.CHECKED else None,
        state=state,
        flags=flags,
        changed_at=datetime(2026, 12, 26, 9, 0, tzinfo=UTC),
    )


def _rerun(
    store: InMemoryReviewStore,
    ai: ScriptedAi,
    *,
    matches: MatchOutcome,
    playbook: Playbook | None = None,
) -> None:
    deps: RunDeps = dataclasses.replace(make_deps(store, ai_client=ai))
    recheck_new_clauses(
        review_id=ReviewId(REVIEW),
        playbook=playbook if playbook is not None else _playbook(),
        matches=matches,
        outputs=_outputs(),
        parties=(),
        deps=deps,
        detector=FakePiiDetector({}),
        cancel=never_cancelled,
    )


def _only(store: InMemoryReviewStore) -> NewClause:
    (clause,) = store.load_new_clauses(ReviewId(REVIEW))
    return clause


def test_a_rerun_does_not_send_an_unconfirmed_name_to_the_ai() -> None:
    text = "Ask Zorblax to pay within 30 days."
    start = text.index("Zorblax")
    planted = PiiSuggestion(
        span=Span(start=start, end=start + len("Zorblax")),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    store = _store()
    store.save_new_clause(_clause(text, SuggestionState.NOT_RECHECKED))
    ai = ScriptedAi({"extract": [EXTRACT], "judge": [JUDGE]})
    deps: RunDeps = dataclasses.replace(make_deps(store, ai_client=ai))
    recheck_new_clauses(
        review_id=ReviewId(REVIEW),
        playbook=_playbook(),
        matches=_matches(P, W, Y),
        outputs=_outputs(),
        parties=(),
        deps=deps,
        cancel=never_cancelled,
        detector=FakePiiDetector({text: (planted,)}),
    )
    assert ai.requests == []
    assert _only(store).state is SuggestionState.NOT_RECHECKED


def test_a_rerun_keeps_an_unsure_clause_unsure_with_its_reason() -> None:
    store = _store()
    store.save_new_clause(
        _clause(
            "Payment is due within 99 days.", SuggestionState.UNSURE, (SuggestionFlag.SCAN_FAILED,)
        )
    )
    ai = ScriptedAi({"extract": [EXTRACT], "judge": [JUDGE]})
    _rerun(store, ai, matches=_matches(P, W, Y))
    clause = _only(store)
    assert clause.state is SuggestionState.UNSURE
    assert clause.flags == (SuggestionFlag.SCAN_FAILED,)
    assert ai.requests == []


def test_a_rerun_marks_an_unsure_clause_not_missing_when_the_position_is_found() -> None:
    store = _store()
    store.save_new_clause(
        _clause(
            "Payment is due within 30 days.",
            SuggestionState.UNSURE,
            (SuggestionFlag.REFERENCE_UNKNOWN,),
        )
    )
    _rerun(store, ScriptedAi({}), matches=_matches(W, Y, found=(P,)))
    clause = _only(store)
    assert clause.state is SuggestionState.UNSURE
    assert clause.flags == (SuggestionFlag.REFERENCE_UNKNOWN, SuggestionFlag.NOT_MISSING)


def test_a_clause_whose_position_left_the_playbook_is_not_checked() -> None:
    store = _store()
    store.save_new_clause(_clause("Payment is due within 30 days.", SuggestionState.CHECKED))
    playbook = dataclasses.replace(_playbook(), positions=_playbook().positions[1:])
    ai = ScriptedAi({})
    _rerun(store, ai, matches=_matches(W, Y), playbook=playbook)
    clause = _only(store)
    assert clause.state is SuggestionState.NOT_RECHECKED
    assert clause.level is None
    assert ai.requests == []


def test_a_failed_match_is_not_missing_for_a_new_clause() -> None:
    failed = MatchOutcome(
        matches=(
            PositionMatch(position_id=P, result=CallFailed(code="model_timeout")),
            PositionMatch(position_id=W, result=NothingFound(position_id=W, searches=())),
            PositionMatch(position_id=Y, result=NothingFound(position_id=Y, searches=())),
        ),
        governing_law=(),
        dropped_ids=0,
    )
    result, ai, _store = _edit("Payment is due within 30 days.", can_ask=False, matches=failed)
    assert result == NotAllowed(reason=NotRewritable.NOT_MISSING_NOW)
    assert ai.requests == []


def test_a_rerun_with_a_failed_match_is_not_rechecked_and_not_missing() -> None:
    failed = MatchOutcome(
        matches=(PositionMatch(position_id=P, result=CallFailed(code="model_timeout")),),
        governing_law=(),
        dropped_ids=0,
    )
    store = _store()
    store.save_new_clause(_clause("Payment is due within 30 days.", SuggestionState.CHECKED))
    ai = ScriptedAi({})
    _rerun(store, ai, matches=failed)
    clause = _only(store)
    assert clause.state is SuggestionState.NOT_RECHECKED
    assert clause.flags == ()
    assert ai.requests == []


def test_a_defined_term_that_is_a_known_name_goes_out_as_its_placeholder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from clause_tracer.cli import new_clause as module
    from clause_tracer.core import PlaceholderEntity, PlaceholderKind

    outputs = _outputs()
    placeholder = outputs["anonymise"]
    assert isinstance(placeholder, PlaceholderText)
    document = outputs["read"]
    assert isinstance(document, Document)
    start = document.text.index("Developer")
    named = PlaceholderEntity(
        id="person-9",
        kind=PlaceholderKind.PERSON,
        number=9,
        spans=(Span(start=start, end=start + len("Developer")),),
    )
    outputs["anonymise"] = replace(placeholder, entities=(*placeholder.entities, named))
    captured: dict[str, object] = {}
    real = new_clause_slots

    def spy(**kwargs: object) -> dict[str, str]:
        captured.update(kwargs)
        return real(**kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(module, "new_clause_slots", spy, raising=False)
    store = _store()
    ai = ScriptedAi({"new_clause": [NUMBER_GOOD], "extract": [EXTRACT], "judge": [JUDGE]})
    deps: RunDeps = dataclasses.replace(make_deps(store, ai_client=ai))
    module.write_new_clause(
        review_id=ReviewId(REVIEW),
        position_id=P,
        instruction=None,
        outputs=outputs,
        playbook=_playbook(),
        matches=_matches(P, W, Y),
        levels={},
        parties=(),
        deps=deps,
        detector=FakePiiDetector({}),
        cancel=never_cancelled,
    )
    terms = captured["defined_terms"]
    assert isinstance(terms, tuple)
    assert "Developer" not in terms
    assert any(term.startswith("⟦") for term in terms)


def _without_p() -> Playbook:
    base = _playbook()
    return dataclasses.replace(base, positions=base.positions[1:])


def test_a_scan_failed_clause_stays_unsure_on_a_failed_match_with_no_call() -> None:
    store = _store()
    store.save_new_clause(
        _clause(
            "Payment is due within 99 days.", SuggestionState.UNSURE, (SuggestionFlag.SCAN_FAILED,)
        )
    )
    ai = ScriptedAi({})
    failed = MatchOutcome(
        matches=(PositionMatch(position_id=P, result=CallFailed(code="model_timeout")),),
        governing_law=(),
        dropped_ids=0,
    )
    _rerun(store, ai, matches=failed)
    clause = _only(store)
    assert clause.state is SuggestionState.UNSURE
    assert clause.flags == (SuggestionFlag.SCAN_FAILED,)
    assert ai.requests == []


def test_two_reruns_with_the_position_missing_keep_the_scan_flag_with_no_call() -> None:
    store = _store()
    store.save_new_clause(
        _clause(
            "Payment is due within 99 days.", SuggestionState.UNSURE, (SuggestionFlag.SCAN_FAILED,)
        )
    )
    ai = ScriptedAi({})
    _rerun(store, ai, matches=_matches(P, W, Y))
    _rerun(store, ai, matches=_matches(P, W, Y))
    clause = _only(store)
    assert clause.state is SuggestionState.UNSURE
    assert clause.flags == (SuggestionFlag.SCAN_FAILED,)
    assert ai.requests == []


def test_a_found_position_adds_not_missing_and_missing_again_takes_it_away() -> None:
    store = _store()
    store.save_new_clause(
        _clause(
            "Payment is due within 99 days.", SuggestionState.UNSURE, (SuggestionFlag.SCAN_FAILED,)
        )
    )
    ai = ScriptedAi({})
    _rerun(store, ai, matches=_matches(W, Y, found=(P,)))
    assert _only(store).flags == (SuggestionFlag.SCAN_FAILED, SuggestionFlag.NOT_MISSING)
    _rerun(store, ai, matches=_matches(P, W, Y))
    clause = _only(store)
    assert clause.state is SuggestionState.UNSURE
    assert clause.flags == (SuggestionFlag.SCAN_FAILED,)
    assert ai.requests == []


def test_a_position_that_leaves_and_comes_back_keeps_the_scan_flag_with_no_call() -> None:
    store = _store()
    store.save_new_clause(
        _clause(
            "Payment is due within 99 days.", SuggestionState.UNSURE, (SuggestionFlag.SCAN_FAILED,)
        )
    )
    ai = ScriptedAi({})
    _rerun(store, ai, matches=_matches(W, Y), playbook=_without_p())
    assert _only(store).flags == (SuggestionFlag.SCAN_FAILED,)
    _rerun(store, ai, matches=_matches(P, W, Y))
    clause = _only(store)
    assert clause.state is SuggestionState.UNSURE
    assert clause.flags == (SuggestionFlag.SCAN_FAILED,)
    assert ai.requests == []


def _write_once(deps: RunDeps, *, instruction: str | None = None, detector=None):  # type: ignore[no-untyped-def]
    return write_new_clause(
        review_id=ReviewId(REVIEW),
        position_id=P,
        instruction=instruction,
        outputs=_outputs(),
        playbook=_playbook(),
        matches=_matches(P, W, Y),
        levels={},
        parties=(),
        deps=deps,
        detector=detector or FakePiiDetector({}),
        cancel=never_cancelled,
        confirmed=frozenset(),
        save=False,
    )


def test_a_regenerate_asks_the_writing_call_again() -> None:
    # Two writes of the same request each ask the AI for the new clause (S12D-M4-T5).
    ai = ScriptedAi(
        {"new_clause": [NUMBER_GOOD, NUMBER_GOOD], "extract": [EXTRACT], "judge": [JUDGE]}
    )
    deps: RunDeps = dataclasses.replace(make_deps(_store(), ai_client=ai))
    _write_once(deps)
    _write_once(deps)
    assert [request.step for request in ai.requests].count("new_clause") == 2


def test_a_recheck_of_the_same_new_wording_asks_no_call_again() -> None:
    # The re-check of a clause still reuses its finished call (S12D-M4-T5).
    ai = ScriptedAi(
        {"new_clause": [NUMBER_GOOD, NUMBER_GOOD], "extract": [EXTRACT], "judge": [JUDGE]}
    )
    deps: RunDeps = dataclasses.replace(make_deps(_store(), ai_client=ai))
    _write_once(deps)
    _write_once(deps)
    assert [request.step for request in ai.requests].count("extract") == 1


def test_a_confirmed_typed_item_is_stored_as_typed() -> None:
    # A confirmed item is stored in the words the user reads, not as a new placeholder (S12D-M4-T5).
    text = "Ask Zorblax to pay within 30 days."
    start = text.index("Zorblax")
    planted = PiiSuggestion(
        span=Span(start=start, end=start + len("Zorblax")),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    store = _store()
    deps: RunDeps = dataclasses.replace(make_deps(store, ai_client=ScriptedAi({})))
    result = edit_new_clause(
        review_id=ReviewId(REVIEW),
        position_id=P,
        text=text,
        outputs=_outputs(),
        playbook=_playbook(),
        matches=_matches(P, W, Y),
        parties=(),
        deps=deps,
        detector=FakePiiDetector({text: (planted,)}),
        cancel=never_cancelled,
        can_ask=False,
        confirmed=frozenset({"Zorblax"}),
    )
    assert isinstance(result, NewClauseSaved)
    assert result.clause.after.text == text
    assert "⟦" not in result.clause.after.text


class _EchoAi(ScriptedAi):
    """Writes the token of the instruction back, as an AI copies a placeholder."""

    def complete(self, request):  # type: ignore[no-untyped-def]
        if request.step == "new_clause":
            token = re.search(r"Ask (⟦[^⟧]+⟧)", repr(request))
            assert token is not None
            reply = f'{{"text":"Ask {token.group(1)} to pay within 30 days."}}'
            return dataclasses.replace(super().complete(request), text=reply)
        return super().complete(request)


def test_a_confirmed_instruction_item_is_stored_as_typed() -> None:
    instruction = "Ask Zorblax."
    start = instruction.index("Zorblax")
    planted = PiiSuggestion(
        span=Span(start=start, end=start + len("Zorblax")),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    ai = _EchoAi({"new_clause": ["{}"], "extract": [EXTRACT], "judge": [JUDGE]})
    deps: RunDeps = dataclasses.replace(make_deps(_store(), ai_client=ai))
    result = write_new_clause(
        review_id=ReviewId(REVIEW),
        position_id=P,
        instruction=instruction,
        outputs=_outputs(),
        playbook=_playbook(),
        matches=_matches(P, W, Y),
        levels={},
        parties=(),
        deps=deps,
        detector=FakePiiDetector({instruction: (planted,)}),
        cancel=never_cancelled,
        confirmed=frozenset({"Zorblax"}),
        save=False,
    )
    assert isinstance(result, NewClauseSaved)
    assert "Zorblax" in result.clause.after.text
    assert "⟦" not in result.clause.after.text


def test_a_typed_clause_equal_to_the_pending_ai_clause_stays_ai_written() -> None:
    text = "Payment is due within 30 days of the invoice."
    pending = _clause(text, SuggestionState.CHECKED)
    result, _ai, _store = _edit(text, can_ask=False, known=(pending,))
    assert isinstance(result, NewClauseSaved)
    assert result.clause.after.written_by is WrittenBy.AI
    assert result.clause.instruction == pending.instruction


def test_a_changed_typed_clause_is_user_written() -> None:
    pending = _clause("Payment is due within 30 days of the invoice.", SuggestionState.CHECKED)
    result, _ai, _store = _edit(
        "Payment is due within 60 days of the invoice.", can_ask=False, known=(pending,)
    )
    assert isinstance(result, NewClauseSaved)
    assert result.clause.after.written_by is WrittenBy.USER


def test_an_unchanged_ai_clause_with_a_new_name_keeps_its_question() -> None:
    text = "Ask Zorblax to pay within 30 days."
    start = text.index("Zorblax")
    planted = PiiSuggestion(
        span=Span(start=start, end=start + len("Zorblax")),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    pending = _clause(text, SuggestionState.NOT_RECHECKED)
    result, _ai, _store = _edit(
        text,
        can_ask=False,
        known=(pending,),
        detector=FakePiiDetector({text: (planted,)}),
    )
    assert isinstance(result, NewClauseSaved)
    assert result.new_items is not None
    assert result.clause.after.written_by is WrittenBy.AI


def test_an_unsure_pending_ai_clause_is_returned_unchanged() -> None:
    text = "Payment is due within 30 days of the invoice."
    pending = _clause(text, SuggestionState.UNSURE, (SuggestionFlag.SCAN_FAILED,))
    result, ai, _store = _edit(text, can_ask=True, known=(pending,))
    assert isinstance(result, NewClauseSaved)
    assert result.clause == pending
    assert ai.requests == []
