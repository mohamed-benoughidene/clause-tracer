"""The re-check of one rewritten clause (S11-M3-T5)."""

from decimal import Decimal

from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli.rewrite_recheck import RecheckDone, RecheckRefused, recheck_wording
from clause_tracer.cli.runner import step_ai_caller, step_call_settings
from clause_tracer.cli.tests.steps_for_tests import (
    make_deps,
    make_row,
    never_cancelled,
)
from clause_tracer.core import (
    Direction,
    InMemoryReviewStore,
    Level,
    ModelServiceError,
    NumberRule,
    Playbook,
    PlaybookId,
    Position,
    PositionId,
    PositionType,
    ReviewId,
    Settings,
    Unit,
    WordsRule,
)

REVIEW = ReviewId("r1")
P = PositionId("payment-terms")
W = PositionId("w")
WORDING = "5.4 Invoices will be paid within 30 days of the invoice date.\n"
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


def _playbook(*positions: Position) -> Playbook:
    return Playbook(
        id=PlaybookId("pb-1"),
        schema_version=1,
        name="Recheck",
        side="service provider",
        customer_id=None,
        positions=positions,
        starter=False,
    )


def _settings(*, step_models: tuple[tuple[str, str], ...] = ()) -> Settings:
    return Settings(
        default_model="m1",
        step_models=step_models,
        private_mode_default=True,
        send_why_notes=False,
        auto_delete_days=30,
        data_dir="unused",
        log_level="info",
    )


def _recheck(
    replies: dict[str, list[str | type[ModelServiceError]]],
    *,
    affected: tuple[PositionId, ...] = (P,),
    after: str = WORDING,
    playbook: Playbook | None = None,
    settings: Settings | None = None,
) -> tuple[RecheckDone | RecheckRefused, ScriptedAi, InMemoryReviewStore]:
    store = InMemoryReviewStore()
    store.create_review(make_row("r1"))
    ai = ScriptedAi(replies)
    deps = make_deps(store, ai_client=ai, settings=settings)
    result = recheck_wording(
        review_id=REVIEW,
        playbook=playbook or _playbook(_number_position(), _words_position()),
        affected=affected,
        after=after,
        caller_for=lambda step: step_ai_caller(
            review_id=REVIEW, step=step, deps=deps, cancel=never_cancelled
        ),
        settings_for=lambda step: step_call_settings(deps, REVIEW, step),
        cancel=never_cancelled,
    )
    return result, ai, store


def test_a_number_that_is_preferred() -> None:
    result, ai, store = _recheck({"extract": [EXTRACT]})
    assert result == RecheckDone(levels=((P, Level.PREFERRED),))
    assert [request.step for request in ai.requests] == ["extract"]
    assert len(store.load_records(REVIEW)) == 1


def test_a_quote_that_is_not_in_the_wording_gives_unsure() -> None:
    bad = EXTRACT.replace("within 30 days", "within 99 days")
    result, _ai, _store = _recheck({"extract": [bad, bad]})
    assert result == RecheckDone(levels=((P, Level.UNSURE),))


def test_a_words_position_uses_the_judge_step() -> None:
    result, ai, store = _recheck({"extract": [EXTRACT], "judge": [JUDGE]}, affected=(P, W))
    assert result == RecheckDone(levels=((P, Level.PREFERRED), (W, Level.ACCEPTABLE)))
    assert sorted(request.step for request in ai.requests) == ["extract", "judge"]
    records = store.load_records(REVIEW)
    assert len(records) == 2
    assert {record.step for record in records} == {"extract", "judge"}


def test_each_step_uses_its_own_model() -> None:
    result, ai, _store = _recheck(
        {"extract": [EXTRACT], "judge": [JUDGE]},
        affected=(P, W),
        settings=_settings(step_models=(("extract", "ex"), ("judge", "ju"))),
    )
    assert isinstance(result, RecheckDone)
    models = {request.step: request.model for request in ai.requests}
    assert models == {"extract": "ex", "judge": "ju"}


def test_wording_that_is_two_clauses_is_refused() -> None:
    result, ai, _store = _recheck({}, after="5.4 A.\n5.5 B.\n")
    assert result == RecheckRefused()
    assert ai.requests == []


def test_a_placeholder_in_the_wording_is_not_sent_as_a_token() -> None:
    after = "5.4 The ⟦Person 1⟧ will pay within 30 days.\n"
    _result, ai, _store = _recheck({"extract": ['{"values":[]}']}, after=after)
    assert ai.requests
    messages = [message.text for request in ai.requests for message in request.messages]
    # The prompt's own placeholder rule gives ⟦Person 1⟧ once as its example,
    # so a second one would be the clause text sent as a token.
    assert all(text.count("⟦Person 1⟧") <= 1 for text in messages)
    assert any("[Person 1]" in text for text in messages)


def test_levels_follow_the_order_of_affected() -> None:
    result, _ai, _store = _recheck({"extract": [EXTRACT], "judge": [JUDGE]}, affected=(P, W))
    assert isinstance(result, RecheckDone)
    assert tuple(position_id for position_id, _level in result.levels) == (P, W)


def test_no_affected_position_gives_no_levels() -> None:
    result, ai, _store = _recheck({}, affected=())
    assert result == RecheckDone(levels=())
    assert ai.requests == []
