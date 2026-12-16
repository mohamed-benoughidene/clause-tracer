"""The real replies of a review as contract test cases (S10-M3-T1)."""

import dataclasses
import io
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest

import clause_tracer.ingest
from clause_tracer.adapters.openrouter.tests.contract_run import (
    load_cases,
    reply_summary,
    run_case,
)
from clause_tracer.adapters.storage.codec import encode
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.set_fixtures import main, real_case
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.steps_for_tests import make_row
from clause_tracer.core import (
    AiRecord,
    AiReply,
    AiRequest,
    CallInputs,
    DerivedRecord,
    Document,
    Party,
    PrivacyMode,
    PromptMessage,
    RawKind,
    RawRecord,
    RecordId,
    ReviewId,
    Usage,
    request_sha256,
)
from clause_tracer.ingest import read_file

NOW = datetime(2026, 12, 16, 9, 0, 0, tzinfo=UTC)
REVIEW = ReviewId("review-1")
SAMPLE = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
NAME = "Zebulon Quillfeather"


def _stdout(env: CliEnv) -> str:
    return cast(io.StringIO, env.stdout).getvalue()


def _public_document() -> Document:
    return read_file(SAMPLE.read_bytes(), name="developer-agreement.txt")


def _reply(text: str) -> AiReply:
    return AiReply(
        raw_body=text.encode(),
        text=text,
        model_used="anthropic/claude-haiku-5.5",
        provider_used="Google",
        usage=Usage(
            input_tokens=10,
            cached_input_tokens=0,
            output_tokens=5,
            cost_usd=Decimal("0.0010"),
        ),
        generation_id="gen-1",
    )


def _record(
    number: int,
    *,
    step: str = "match_position",
    call_key: str = "1",
    reply: AiReply | None = None,
    error_code: str | None = None,
) -> AiRecord:
    request = AiRequest(
        step=step,
        prompt_id=step,
        prompt_version=1,
        inputs=CallInputs(call_key=call_key),
        messages=(PromptMessage(role="user", text="Position: Payment terms"),),
        schema_id="schema",
        json_schema={"type": "object"},
        model="anthropic/claude-haiku-5.5",
        privacy_mode=PrivacyMode.ON,
        max_tokens=100,
    )
    return AiRecord(
        record_id=RecordId(f"rec-{number}"),
        schema_version=1,
        review_id=REVIEW,
        step=step,
        attempt=1,
        request_sha256=request_sha256(request),
        request=request,
        reply=reply,
        error_code=error_code,
        started_at=NOW,
        finished_at=NOW,
    )


def _saved(
    tmp_path: Path,
    *,
    document: Document | None = None,
    records: tuple[AiRecord, ...] = (),
    parties: tuple[Party, ...] = (),
) -> tuple[CliEnv, ReviewId]:
    """One app with a review that holds the given read record, calls and parties."""

    env = make_env(tmp_path)
    with open_engine(env) as engine:
        store = engine.store
        store.create_review(make_row(str(REVIEW)))
        if document is not None:
            store.save_derived(
                DerivedRecord(
                    record_id=RecordId("read-1"),
                    schema_version=1,
                    review_id=REVIEW,
                    step="read",
                    step_version=2,
                    cache_key="read-key",
                    output=encode(document),
                    finished_at=NOW,
                )
            )
        for record in records:
            store.save_record(record)
        if parties:
            store.save_raw(
                RawRecord(
                    record_id=RecordId("party-1"),
                    schema_version=1,
                    review_id=REVIEW,
                    kind=RawKind.PARTY_DETAILS,
                    payload=encode(parties),
                    saved_at=NOW,
                )
            )
    return env, REVIEW


def test_a_real_case_runs_through_the_contract_suite() -> None:
    case = next(item for item in load_cases() if item["id"] == "ok_cache_read")
    outcome = run_case(case)
    assert outcome.reply is not None
    replayed = run_case(real_case(_record(1, reply=outcome.reply)))
    assert replayed.error is None
    assert replayed.reply is not None
    assert reply_summary(replayed.reply) == case["expect"]["reply"]
    assert replayed.requests == case["requests"]
    assert replayed.unused == 0


def test_a_record_without_a_reply_raises() -> None:
    with pytest.raises(ValueError) as caught:
        real_case(_record(1))
    assert str(caught.value) == "no reply"


def test_one_case_for_each_step(tmp_path: Path) -> None:
    records = (
        _record(1, call_key="1", reply=_reply('{"clause_ids": []}')),
        _record(2, call_key="2", reply=_reply('{"clause_ids": ["c1"]}')),
        _record(3, step="match_clause", call_key="batch1", reply=_reply('{"clauses": []}')),
    )
    env, review_id = _saved(tmp_path, document=_public_document(), records=records)
    out = tmp_path / "real_cases.json"
    code = main(["--review", str(review_id), "--out", str(out)], env=env)
    assert code == 0
    cases = json.loads(out.read_text(encoding="utf-8"))
    assert [case["id"] for case in cases] == ["real_match_position", "real_match_clause"]
    assert cases[0]["expect"]["reply"]["text"] == '{"clause_ids": []}'


def test_a_party_name_writes_nothing(tmp_path: Path) -> None:
    records = (_record(1, reply=_reply(f'{{"note": "{NAME}"}}')),)
    env, review_id = _saved(
        tmp_path,
        document=_public_document(),
        records=records,
        parties=(Party(name=NAME, address=None, yours=True),),
    )
    out = tmp_path / "real_cases.json"
    code = main(["--review", str(review_id), "--out", str(out)], env=env)
    assert code == 1
    assert "redaction: party" in _stdout(env)
    assert not out.exists()


def test_a_failed_group_is_counted(tmp_path: Path) -> None:
    records = (
        _record(1, step="match_clause", call_key="batch1", reply=_reply('{"clauses": []}')),
        _record(2, step="match_clause", call_key="batch2", reply=_reply('{"clauses": []}')),
        _record(3, step="match_clause", call_key="batch2", error_code="model_timeout"),
    )
    env, review_id = _saved(tmp_path, document=_public_document(), records=records)
    code = main(["--review", str(review_id), "--count-only"], env=env)
    assert code == 0
    assert "failed groups 1" in _stdout(env)


def test_count_only_writes_nothing(tmp_path: Path) -> None:
    records = (_record(1, reply=_reply('{"clause_ids": []}')),)
    env, review_id = _saved(tmp_path, document=_public_document(), records=records)
    out = tmp_path / "real_cases.json"
    code = main(["--review", str(review_id), "--out", str(out), "--count-only"], env=env)
    assert code == 0
    assert "calls 1, output tokens 5, largest 5, failed groups 0" in _stdout(env)
    assert not out.exists()


def test_a_review_of_another_text_writes_nothing(tmp_path: Path) -> None:
    records = (_record(1, reply=_reply('{"clause_ids": []}')),)
    document = dataclasses.replace(_public_document(), text="Another contract.")
    env, review_id = _saved(tmp_path, document=document, records=records)
    out = tmp_path / "real_cases.json"
    code = main(["--review", str(review_id), "--out", str(out)], env=env)
    assert code == 1
    assert "not the public sample" in _stdout(env)
    assert not out.exists()


def test_no_review_returns_2(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    out = tmp_path / "real_cases.json"
    code = main(["--review", "missing", "--out", str(out)], env=env)
    assert code == 2
    assert "not ready missing" in _stdout(env)
    assert not out.exists()
