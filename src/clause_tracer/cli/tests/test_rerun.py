"""The `rerun` command and the carry rules of Spec 6.3 (S8-M7-T4)."""

import dataclasses
import io
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest

import clause_tracer.ingest
from clause_tracer.adapters.keyring import InMemoryPasswordBackend
from clause_tracer.adapters.storage.codec import decode, encode
from clause_tracer.cli._wiring import CancelFlag
from clause_tracer.cli.commands import privacy, resume, review, send
from clause_tracer.cli.engine import Engine, open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.rerun import CarryResult, carry_checks, rerun
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.cli.tests.steps_for_tests import NOW, CountingClient
from clause_tracer.cli.words import plain_words
from clause_tracer.core import (
    AiClient,
    AiReply,
    AiRequest,
    CheckDecision,
    ClauseId,
    Direction,
    Level,
    NumberRule,
    Party,
    Playbook,
    PlaybookId,
    Position,
    PositionCheck,
    PositionId,
    PositionType,
    RawKind,
    ReviewId,
    ReviewRow,
    ReviewStatus,
    Suggestion,
    SuggestionFlag,
    SuggestionLevel,
    SuggestionState,
    Unit,
    Usage,
    Wording,
    WrittenBy,
)

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
SAMPLE_PLAYBOOK = Path(__file__).parents[1] / "samples" / "one-position.ctplaybook"
_REVIEW = ReviewId("review-1")
_PLAYBOOK_ID = PlaybookId("pb-rerun")
_OLD_LIMIT = Decimal(15)


def _position(*, topic: str = "Days until I'm paid", limit: Decimal = _OLD_LIMIT) -> Position:
    return Position(
        id=PositionId("p1"),
        topic=topic,
        type=PositionType.NUMBER,
        rule=NumberRule(
            unit=Unit.DAYS,
            direction=Direction.LOWER_IS_BETTER,
            preferred_limit=limit,
            acceptable_limit=Decimal(30),
        ),
        missing_level=Level.UNSURE,
        why_note=None,
    )


def _playbook(*positions: Position) -> Playbook:
    return Playbook(
        id=_PLAYBOOK_ID,
        schema_version=1,
        name="Rerun",
        side="service provider",
        customer_id=None,
        positions=positions,
        starter=False,
    )


def _check(
    *,
    decision: CheckDecision | None = CheckDecision.CHANGED,
    label: Level | None = Level.PREFERRED,
) -> PositionCheck:
    return PositionCheck(
        review_id=_REVIEW,
        position_id=PositionId("p1"),
        schema_version=1,
        decision=decision,
        your_label=label,
        note=Wording(text="Kept my note.", written_by=WrittenBy.USER),
        changed_at=NOW,
    )


def test_unchanged_position_keeps_its_check() -> None:
    old = _playbook(_position())
    check = _check()
    result = carry_checks(old, old, (check,), NOW)
    assert result == CarryResult(kept=(check,), reset=(), orphaned=())


def test_changed_position_keeps_its_note_and_loses_its_decision_and_label() -> None:
    old = _playbook(_position(limit=_OLD_LIMIT))
    new = _playbook(_position(limit=Decimal(10)))
    check = _check()
    later = datetime(2026, 12, 10, 9, 0, 0)
    result = carry_checks(old, new, (check,), later)
    assert result.kept == ()
    assert result.orphaned == ()
    assert len(result.reset) == 1
    reset = result.reset[0]
    assert reset.decision is None
    assert reset.your_label is None
    assert reset.note == check.note
    assert reset.changed_at == later


def test_removed_position_is_orphaned_and_nothing_is_deleted() -> None:
    old = _playbook(_position())
    new = _playbook()
    check = _check()
    result = carry_checks(old, new, (check,), NOW)
    assert result == CarryResult(kept=(), reset=(), orphaned=(check,))


def _ready_review(tmp_path: Path) -> tuple[CliEnv, ReviewId]:
    env = make_env(tmp_path, ai_client=CountingClient())
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=SAMPLE_PLAYBOOK)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    type_one_party(env, review_id)
    privacy(env, review_id=review_id, confirm=True)
    send(env, review_id=review_id)
    return env, review_id


def _change_limit(env: CliEnv, review_id: ReviewId, *, topic: str | None = None) -> None:
    """Change the playbook's one position: its limit, or its topic when given."""

    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        playbook = engine.store.load_playbook(row.playbook_id)
        assert playbook is not None
        position = playbook.positions[0]
        rule = position.rule
        assert isinstance(rule, NumberRule)
        if topic is None:
            changed = dataclasses.replace(
                position, rule=dataclasses.replace(rule, preferred_limit=rule.preferred_limit + 1)
            )
        else:
            changed = dataclasses.replace(position, topic=topic)
        engine.store.save_playbook(dataclasses.replace(playbook, positions=(changed,)))


def _stdout(env: CliEnv) -> str:
    return cast(io.StringIO, env.stdout).getvalue()


def test_rerun_is_refused_unless_ready_or_done(tmp_path: Path) -> None:
    env = make_env(tmp_path, ai_client=CountingClient())
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=SAMPLE_PLAYBOOK)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    type_one_party(env, review_id)
    privacy(env, review_id=review_id, confirm=True)
    try:
        rerun(env, review_id=review_id)
    except CommandRefused as refusal:
        assert refusal.key == "not_ready_to_rerun"
    else:
        raise AssertionError("a draft must be refused")
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.DRAFT


def test_rerun_is_refused_when_the_playbook_is_deleted(tmp_path: Path) -> None:
    env, review_id = _ready_review(tmp_path)
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        engine.store.delete_playbook(row.playbook_id)
    try:
        rerun(env, review_id=review_id)
    except CommandRefused as refusal:
        assert refusal.key == "playbook_deleted"
    else:
        raise AssertionError("a deleted playbook must refuse the re-run")


def test_rerun_saves_a_new_snapshot_and_keeps_the_old_one(tmp_path: Path) -> None:
    env, review_id = _ready_review(tmp_path)
    with open_engine(env) as engine:
        first = engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)[0].payload
    _change_limit(env, review_id)
    assert rerun(env, review_id=review_id) is ExitCode.OK
    with open_engine(env) as engine:
        snapshots = engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)
        playbook = engine.store.load_playbook(_row(engine, review_id).playbook_id)
    assert len(snapshots) == 2
    assert snapshots[0].payload == first
    assert playbook is not None
    assert snapshots[1].payload == encode(playbook)


def _row(engine: Engine, review_id: ReviewId) -> ReviewRow:
    row = engine.store.load_review(review_id)
    assert row is not None
    return row


def test_rerun_keeps_the_privacy_check(tmp_path: Path) -> None:
    env, review_id = _ready_review(tmp_path)
    with open_engine(env) as engine:
        before = engine.store.load_raw(review_id, RawKind.CONFIRMED_PLACEHOLDERS)
    _change_limit(env, review_id)
    rerun(env, review_id=review_id)
    with open_engine(env) as engine:
        after = engine.store.load_raw(review_id, RawKind.CONFIRMED_PLACEHOLDERS)
    assert len(before) == 1
    assert after == before


def test_rerun_prints_the_party_line_and_no_call_count(tmp_path: Path) -> None:
    env, review_id = _ready_review(tmp_path)
    _change_limit(env, review_id)
    rerun(env, review_id=review_id)
    out = _stdout(env)
    assert plain_words("rerun_party_kept", None, {}) in out
    assert "AI calls" not in out


def test_steps_before_the_snapshot_hit_the_cache(tmp_path: Path) -> None:
    env, review_id = _ready_review(tmp_path)
    with open_engine(env) as engine:
        split_before = engine.store.load_latest_derived(review_id, "split")
        match_before = engine.store.load_latest_derived(review_id, "match")
    assert split_before is not None
    assert match_before is not None
    _change_limit(env, review_id)
    rerun(env, review_id=review_id)
    with open_engine(env) as engine:
        split_after = engine.store.load_latest_derived(review_id, "split")
        match_after = engine.store.load_latest_derived(review_id, "match")
    assert split_after is not None
    assert match_after is not None
    assert split_after.cache_key == split_before.cache_key
    assert match_after.cache_key != match_before.cache_key


def test_rerun_without_an_ai_client_changes_nothing(tmp_path: Path) -> None:
    env, review_id = _ready_review(tmp_path)
    with open_engine(env) as engine:
        engine.store.save_position_check(dataclasses.replace(_check(), review_id=review_id))
        engine.store.set_status(review_id, ReviewStatus.DONE, NOW)
    no_client = dataclasses.replace(env, ai_client=None)
    with open_engine(no_client) as engine:
        snapshots = engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)
        checks = engine.store.load_position_checks(review_id)
        row = engine.store.load_review(review_id)
        assert row is not None
        status = row.status
    with pytest.raises(ValueError):
        rerun(no_client, review_id=review_id)
    with open_engine(no_client) as engine:
        assert engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT) == snapshots
        assert engine.store.load_position_checks(review_id) == checks
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is status


def test_done_moves_to_running_and_ends_ready_to_check(tmp_path: Path) -> None:
    env, review_id = _ready_review(tmp_path)
    with open_engine(env) as engine:
        engine.store.set_status(review_id, ReviewStatus.DONE, NOW)
    assert rerun(env, review_id=review_id) is ExitCode.OK
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.READY_TO_CHECK


def test_a_failed_run_ends_interrupted_and_resume_continues(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    flag = CancelFlag()
    client = CountingClient()
    env = make_env(tmp_path, ai_client=client, cancel_flag=flag, backend=backend)
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=SAMPLE_PLAYBOOK)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    type_one_party(env, review_id)
    privacy(env, review_id=review_id, confirm=True)
    send(env, review_id=review_id)
    _change_limit(env, review_id, topic="Days until the invoice is paid")
    sent = len(client.requests)
    client.on_call = lambda number: flag.set() if number == sent + 2 else None
    assert rerun(env, review_id=review_id) is not ExitCode.OK
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.INTERRUPTED
    resumed = make_env(tmp_path, ai_client=CountingClient(), backend=backend)
    assert resume(resumed, review_id=review_id) is ExitCode.OK
    with open_engine(resumed) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.READY_TO_CHECK


def _parties(env: CliEnv, review_id: ReviewId) -> tuple[tuple[str, str | None, bool], ...]:
    with open_engine(env) as engine:
        records = engine.store.load_raw(review_id, RawKind.PARTY_DETAILS)
        parties = decode(records[-1].payload, tuple[Party, ...], part="party_details")
    return tuple((party.name, party.address, party.yours) for party in parties)


def _two_party_review(tmp_path: Path, *, answer: str) -> tuple[CliEnv, ReviewId, CountingClient]:
    lines = iter(
        [
            "Zebulon Quillfeather",
            "",
            "Ottoline Marchetti",
            "",
            "",
            answer,
        ]
    )
    client = CountingClient()
    env = make_env(tmp_path, ai_client=client, read_line=lambda prompt: next(lines, None))
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=SAMPLE_PLAYBOOK)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    privacy(env, review_id=review_id, confirm=False, party=True)
    privacy(env, review_id=review_id, confirm=True)
    send(env, review_id=review_id)
    return env, review_id, client


def test_enter_keeps_the_party_choice(tmp_path: Path) -> None:
    env, review_id, _client = _two_party_review(tmp_path, answer="")
    before = _parties(env, review_id)
    assert rerun(env, review_id=review_id) is ExitCode.OK
    assert _parties(env, review_id) == before
    text = _stdout(env)
    assert "1. Zebulon Quillfeather" in text
    assert "2. Ottoline Marchetti" in text
    assert "Your party details were kept." in text


def test_a_number_moves_the_party_choice(tmp_path: Path) -> None:
    env, review_id, client = _two_party_review(tmp_path, answer="2")
    before = _parties(env, review_id)
    calls = len(client.requests)
    assert rerun(env, review_id=review_id) is ExitCode.OK
    after = _parties(env, review_id)
    assert after[0][2] is False
    assert after[1][2] is True
    assert [(name, address) for name, address, _ in after] == [
        (name, address) for name, address, _ in before
    ]
    assert len(client.requests) == calls
    assert "Your party details were kept." not in _stdout(env)


def test_a_wrong_number_saves_nothing(tmp_path: Path) -> None:
    env, review_id, _client = _two_party_review(tmp_path, answer="9")
    before = _parties(env, review_id)
    with open_engine(env) as engine:
        snapshots = len(engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT))
    with pytest.raises(CommandRefused) as raised:
        rerun(env, review_id=review_id)
    assert raised.value.key == "bad_party_number"
    assert _parties(env, review_id) == before
    with open_engine(env) as engine:
        assert len(engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)) == snapshots


def test_a_review_with_one_party_runs_as_now(tmp_path: Path) -> None:
    env, review_id = _ready_review(tmp_path)
    before = _parties(env, review_id)
    assert rerun(env, review_id=review_id) is ExitCode.OK
    assert _parties(env, review_id) == before
    text = _stdout(env)
    assert "Your party details were kept." in text
    assert "1. Zebulon Quillfeather" not in text


def test_a_digit_that_is_not_ascii_is_refused(tmp_path: Path) -> None:
    env, review_id, _client = _two_party_review(tmp_path, answer="²")
    before = _parties(env, review_id)
    with pytest.raises(CommandRefused) as raised:
        rerun(env, review_id=review_id)
    assert raised.value.key == "bad_party_number"
    assert _parties(env, review_id) == before


class RerunClient:
    """An AI client that gives one fixed, valid reply for each step, and keeps each request."""

    def complete(self, request: AiRequest) -> AiReply:
        self.requests.append(request)
        text = _REPLIES.get(request.step, "{}")
        return AiReply(
            raw_body=text.encode(),
            text=text,
            model_used=request.model,
            provider_used="test",
            usage=Usage(
                input_tokens=1,
                cached_input_tokens=0,
                output_tokens=1,
                cost_usd=Decimal("0.0001"),
            ),
            generation_id="gen",
        )

    def __init__(self) -> None:
        self.requests: list[AiRequest] = []


_EXTRACT = (
    '{"values":[{"clause_id":"5.4","sentence_ids":["5.4.s1"],"quote":"within 30 days",'
    '"raw_value":"30 days","unit_as_written":null,"start_point_as_written":null,'
    '"answer":null,"condition_quote":null,"vague":false,"amount_text":null,"total_text":null}]}'
)
_REPLIES = {
    "match_position": '{"clause_ids":["5.4"]}',
    "match_clause": (
        '{"clauses":[{"clause_id":"5.4","position_ids":["1"],"names_governing_law":false}]}'
    ),
    "match_pair": '{"answer":true}',
    "extract": _EXTRACT,
    "governing_law": '{"place":null,"quote":null,"clause_id":null}',
    "judge": '{"items":[]}',
    "clause_type": '{"items":[]}',
}


def _reviewed(tmp_path: Path, client: AiClient) -> tuple[CliEnv, ReviewId]:
    env = make_env(tmp_path, ai_client=client)
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=SAMPLE_PLAYBOOK)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    type_one_party(env, review_id)
    privacy(env, review_id=review_id, confirm=True)
    send(env, review_id=review_id)
    return env, review_id


def _save_suggestion(
    env: CliEnv,
    review_id: ReviewId,
    *,
    state: SuggestionState,
    flags: tuple[SuggestionFlag, ...],
    levels: tuple[SuggestionLevel, ...],
) -> Suggestion:
    suggestion = Suggestion(
        review_id=review_id,
        clause_id=ClauseId("5.4"),
        schema_version=1,
        instruction=None,
        after=Wording(
            text="5.4 Invoices will be paid within 30 days of the invoice date.\n",
            written_by=WrittenBy.AI,
        ),
        affected=(PositionId("1"),),
        levels=levels,
        state=state,
        flags=flags,
        changed_at=datetime(2026, 1, 1, tzinfo=NOW.tzinfo),
    )
    with open_engine(env) as engine:
        engine.store.save_suggestion(suggestion)
    return suggestion


def test_rerun_rechecks_the_suggestions(tmp_path: Path) -> None:
    client = RerunClient()
    env, review_id = _reviewed(tmp_path, client)
    _save_suggestion(
        env,
        review_id,
        state=SuggestionState.CHECKED,
        flags=(),
        levels=(SuggestionLevel(position_id=PositionId("1"), level=Level.PREFERRED),),
    )
    _change_limit(env, review_id)
    assert rerun(env, review_id=review_id) is ExitCode.OK
    with open_engine(env) as engine:
        saved = engine.store.load_suggestions(review_id)
    assert len(saved) == 1
    assert saved[0].levels == (
        SuggestionLevel(position_id=PositionId("1"), level=Level.ACCEPTABLE),
    )
    assert saved[0].changed_at == NOW


def test_rerun_keeps_a_scan_failed_flag(tmp_path: Path) -> None:
    client = RerunClient()
    env, review_id = _reviewed(tmp_path, client)
    _save_suggestion(
        env,
        review_id,
        state=SuggestionState.UNSURE,
        flags=(SuggestionFlag.SCAN_FAILED,),
        levels=(),
    )
    _change_limit(env, review_id)
    assert rerun(env, review_id=review_id) is ExitCode.OK
    with open_engine(env) as engine:
        saved = engine.store.load_suggestions(review_id)
    assert saved[0].state is SuggestionState.UNSURE
    assert saved[0].flags == (SuggestionFlag.SCAN_FAILED,)


def test_a_changed_why_note_makes_no_call_and_is_in_no_snapshot(tmp_path: Path) -> None:
    client = RerunClient()
    env, review_id = _reviewed(tmp_path, client)
    calls = len(client.requests)
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        playbook = engine.store.load_playbook(row.playbook_id)
        assert playbook is not None
        noted = dataclasses.replace(playbook.positions[0], why_note="Rent is due monthly.")
        engine.store.save_playbook(dataclasses.replace(playbook, positions=(noted,)))

    assert rerun(env, review_id=review_id) is ExitCode.OK

    assert len(client.requests) == calls
    with open_engine(env) as engine:
        snapshots = engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)
    assert len(snapshots) == 2
    assert all(b"Rent is due monthly." not in one.payload for one in snapshots)


def test_rerun_without_suggestions_makes_no_extra_call(tmp_path: Path) -> None:
    client = RerunClient()
    env, review_id = _reviewed(tmp_path, client)
    calls = len(client.requests)
    assert rerun(env, review_id=review_id) is ExitCode.OK
    assert len(client.requests) == calls
