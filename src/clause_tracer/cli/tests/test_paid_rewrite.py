"""The paid entry point of the stage 11 rewrite checks (S11-G-T1)."""

import dataclasses
import io
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest

import clause_tracer.ingest
from clause_tracer.adapters.storage.codec import decode, encode
from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli import paid_rewrite
from clause_tracer.cli._wiring import new_record_id
from clause_tracer.cli.commands import privacy, review, send
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.paid import ClientFactory
from clause_tracer.cli.spend_guard import SpendLedger
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.cli.tests.steps_for_tests import NOW
from clause_tracer.core import (
    AiClient,
    AiReply,
    AiRequest,
    Playbook,
    RawKind,
    RawRecord,
    ReviewId,
    SpendLimitReachedError,
    Usage,
)

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
SAMPLE_PLAYBOOK = Path(__file__).parents[1] / "samples" / "one-position.ctplaybook"
GOOD = '{"edits":[{"old":"60 days","new":"15 days"}]}'
SETUP_EXTRACT = (
    '{"values":[{"clause_id":"5.4","sentence_ids":["5.4.s1"],"quote":"within 60 days",'
    '"raw_value":"60 days","unit_as_written":null,"start_point_as_written":null,'
    '"answer":null,"condition_quote":null,"vague":false,"amount_text":null,'
    '"total_text":null}]}'
)
EXTRACT = (
    '{"values":[{"clause_id":"5.4","sentence_ids":["5.4.s1"],"quote":"within 15 days",'
    '"raw_value":"15 days","unit_as_written":null,"start_point_as_written":null,'
    '"answer":null,"condition_quote":null,"vague":false,"amount_text":null,'
    '"total_text":null}]}'
)
JUDGE = (
    '{"items":[{"clause_id":"5.4","sentence_ids":["5.4.s1"],'
    '"quote":"within 15 days","level":"preferred"}]}'
)
WORDS = (
    '{"reason": "The wording gives a value.", "reading_1": "One reading.",'
    ' "reading_2": "Another reading.", "question": "Can you confirm?"}'
)
VAGUE = (
    '{"reading_1": "One reading.", "reading_2": "Another reading.", "question": "Can you confirm?"}'
)


def _setup_ai() -> ScriptedAi:
    """The AI of the sent review: it finds clause 5.4 and extracts 60 days (walk-away)."""

    return ScriptedAi(
        {
            "match_position": ['{"clause_ids":["5.4"]}'] * 5,
            "match_clause": [
                '{"clauses":[{"clause_id":"5.4","position_ids":["1"],"names_governing_law":false}]}'
            ]
            * 5,
            "match_pair": ['{"answer":true}'] * 200,
            "extract": [SETUP_EXTRACT] * 50,
            "governing_law": ['{"place":null,"quote":null,"clause_id":null}'] * 50,
            "judge": ['{"items":[]}'] * 50,
            "words_text": [WORDS] * 50,
            "vague_text": [VAGUE] * 50,
            "clause_type": ['{"items":[]}'] * 50,
        }
    )


def _sent_review(tmp_path: Path) -> tuple[CliEnv, ReviewId]:
    """One sent review whose one position is a walk-away that names clause 5.4."""

    env = make_env(tmp_path, ai_client=_setup_ai())
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=SAMPLE_PLAYBOOK)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    type_one_party(env, review_id)
    privacy(env, review_id=review_id, confirm=True)
    assert send(env, review_id=review_id) is ExitCode.OK
    return env, review_id


def _paid_env(env: CliEnv) -> CliEnv:
    """The env of the paid tool: no AI client, and fresh output streams."""

    return dataclasses.replace(env, ai_client=None, stdout=io.StringIO(), stderr=io.StringIO())


def _factory(ai: AiClient) -> ClientFactory:
    def build(key: object, hook: object, on_cost: object) -> AiClient:
        return ai

    return build


def _rewrite_ai() -> ScriptedAi:
    return ScriptedAi(
        {
            "rewrite": [GOOD, GOOD],
            "extract": [EXTRACT, EXTRACT],
            "judge": [JUDGE, JUDGE],
        }
    )


def _run(
    paid: CliEnv, review_id: ReviewId, command: str, factory: ClientFactory, ledger: Path
) -> int:
    return paid_rewrite.main(
        ["--run-limit", "0.25", "--review", str(review_id), command],
        env=paid,
        client_factory=factory,
        ledger_file=ledger,
    )


def _stdout(env: CliEnv) -> str:
    return cast(io.StringIO, env.stdout).getvalue()


def test_rewrite_calls_each_flagged_clause_once_and_shorten_once(tmp_path: Path) -> None:
    env, review_id = _sent_review(tmp_path)
    ai = _rewrite_ai()
    paid = _paid_env(env)
    assert _run(paid, review_id, "rewrite", _factory(ai), tmp_path / "ledger.json") == 0
    rewrites = [request for request in ai.requests if request.step == "rewrite"]
    assert len(rewrites) == 2
    first_texts = [message.text for message in rewrites[0].messages]
    second_texts = [message.text for message in rewrites[1].messages]
    assert all("Shorten it." not in text for text in first_texts)
    assert any("Shorten it." in text for text in second_texts)


def _change_snapshot(env: CliEnv, review_id: ReviewId) -> None:
    """Append a changed playbook snapshot, so the stored match step is stale."""

    with open_engine(env) as engine:
        snapshots = engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)
        playbook = decode(snapshots[-1].payload, Playbook, part="playbook_snapshot")
        position = playbook.positions[0]
        changed = dataclasses.replace(position, topic=position.topic + " again")
        engine.store.save_raw(
            RawRecord(
                record_id=new_record_id(),
                schema_version=1,
                review_id=review_id,
                kind=RawKind.PLAYBOOK_SNAPSHOT,
                payload=encode(dataclasses.replace(playbook, positions=(changed,))),
                saved_at=NOW,
            )
        )


def test_a_stale_review_makes_no_paid_call(tmp_path: Path) -> None:
    env, review_id = _sent_review(tmp_path)
    _change_snapshot(env, review_id)
    ai = ScriptedAi({"rewrite": [GOOD]})
    paid = _paid_env(env)
    ledger = tmp_path / "ledger.json"
    code = _run(paid, review_id, "rewrite", _factory(ai), ledger)
    assert code == int(ExitCode.USAGE)
    assert ai.requests == []
    assert SpendLedger(ledger).total() == Decimal(0)


def test_the_output_has_no_contract_text_and_no_planted_name(tmp_path: Path) -> None:
    env, review_id = _sent_review(tmp_path)
    paid = _paid_env(env)
    assert _run(paid, review_id, "rewrite", _factory(_rewrite_ai()), tmp_path / "ledger.json") == 0
    text = _stdout(paid)
    assert text
    for hidden in ("Karim", "Brightline", "Invoices", "60 days"):
        assert hidden not in text


def test_message_runs_both_tones(tmp_path: Path) -> None:
    env, review_id = _sent_review(tmp_path)
    ai = ScriptedAi({"message_rewrite": ["nope", "nope", "nope", "nope"]})
    paid = _paid_env(env)
    assert _run(paid, review_id, "message", _factory(ai), tmp_path / "ledger.json") == 0
    requests = [request for request in ai.requests if request.step == "message_rewrite"]
    assert len(requests) == 4
    texts = [message.text for request in requests for message in request.messages]
    assert any("Tone: friendly" in text for text in texts)
    assert any("Tone: formal" in text for text in texts)


class _HookedAi:
    """An AI client that follows the guard's hook and reports a cost, as the real one does."""

    def __init__(self, hook: object, replies: list[str]) -> None:
        self._hook = hook
        self._replies = list(replies)
        self.requests: list[AiRequest] = []

    def complete(self, request: AiRequest) -> AiReply:
        assert callable(self._hook)
        self._hook()
        self.requests.append(request)
        text = self._replies.pop(0) if self._replies else "{}"
        return AiReply(
            raw_body=text.encode(),
            text=text,
            model_used=request.model,
            provider_used="test",
            usage=Usage(
                input_tokens=1,
                cached_input_tokens=0,
                output_tokens=1,
                cost_usd=Decimal("0.001"),
            ),
            generation_id="gen",
        )


def test_a_run_that_reaches_its_limit_stops(tmp_path: Path) -> None:
    env, review_id = _sent_review(tmp_path)
    made: list[_HookedAi] = []

    def factory(key: object, hook: object, on_cost: object) -> AiClient:
        ai = _HookedAi(hook, [GOOD, GOOD])
        made.append(ai)
        return ai

    paid = _paid_env(env)
    with pytest.raises(SpendLimitReachedError):
        paid_rewrite.main(
            ["--run-limit", "0.001", "--review", str(review_id), "rewrite"],
            env=paid,
            client_factory=factory,
            ledger_file=tmp_path / "ledger.json",
        )
    assert len(made) == 1
    assert len(made[0].requests) == 1
