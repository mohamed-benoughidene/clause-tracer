"""Stage 9, milestone 6: the paid tool on the Spec 14.5 sample, with no network (S9-M6-T3).

Run 1 replays the saved stage 8 replies. Run 2 sends the same review through the paid tool's
guard and `OpenRouterClient` on a fake transport. A third run has a run limit that is too low:
it must stop with the words of the limit, an Interrupted review and no money figure.
"""

import dataclasses
import io
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import cast

import httpx2

import clause_tracer.ingest
from clause_tracer.adapters.openrouter import OpenRouterClient
from clause_tracer.adapters.openrouter.request import build_body, encode_body
from clause_tracer.cli import paid
from clause_tracer.cli.commands import privacy, review, send, set_key
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.pipeline import ai_input_classes
from clause_tracer.cli.spend_guard import SpendLedger
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.core import AiClient, ReviewId, ReviewStatus
from tests.test_stage9_m5_connected_app import (
    CANARY_KEY,
    COST_PER_CALL,
    RecordingClient,
    _envelope,
)

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"


def _factory(transport: httpx2.BaseTransport) -> paid.ClientFactory:
    def build(
        key: Callable[[], str],
        hook: Callable[[], None],
        on_cost: Callable[[Decimal], None],
    ) -> AiClient:
        return OpenRouterClient(
            key=key,
            transport=transport,
            sleep=lambda seconds: None,
            before_attempt=hook,
            on_failed_cost=on_cost,
        )

    return build


def _answers(tmp_path: Path) -> dict[bytes, bytes]:
    recording = RecordingClient()
    env = make_env(tmp_path / "first", ai_client=recording)
    assert review(env, input_path=SAMPLE_CONTRACT, playbook_path=None) is ExitCode.OK
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    type_one_party(env, review_id)
    assert privacy(env, review_id=review_id, confirm=True) is ExitCode.OK
    assert send(env, review_id=review_id) is ExitCode.OK
    return {
        encode_body(build_body(request)): _envelope(reply.text)
        for request, reply in recording.pairs
    }


def _paid_env(
    tmp_path: Path,
    answers: dict[bytes, bytes],
    limit: Decimal,
    on_request: Callable[[int], None] | None = None,
) -> tuple[CliEnv, SpendLedger]:
    seen: list[int] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(1)
        if on_request is not None:
            on_request(len(seen))
        return httpx2.Response(200, content=answers[bytes(request.content)])

    ledger = SpendLedger(tmp_path / "paid-run-total.json")
    base = dataclasses.replace(
        make_env(tmp_path / "paid"),
        ask_key=lambda prompt: CANARY_KEY,
        input_classes=ai_input_classes(),
    )
    env = paid.with_guard(
        base, limit, ledger, client_factory=_factory(httpx2.MockTransport(handler))
    )
    assert set_key(env) is ExitCode.OK
    assert review(env, input_path=SAMPLE_CONTRACT, playbook_path=None) is ExitCode.OK
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    type_one_party(env, review_id)
    assert privacy(env, review_id=review_id, confirm=True) is ExitCode.OK
    return env, ledger


def _latest(env: CliEnv) -> ReviewId:
    with open_engine(env) as engine:
        return engine.store.list_reviews()[-1]


def test_a_paid_run_reaches_ready_and_the_total_is_the_sum_of_the_costs(tmp_path: Path) -> None:
    answers = _answers(tmp_path)
    env, ledger = _paid_env(tmp_path, answers, Decimal("5"))
    review_id = _latest(env)
    assert send(env, review_id=review_id) is ExitCode.OK
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None and row.status is ReviewStatus.READY_TO_CHECK
        calls = len([r for r in engine.store.load_records(review_id) if r.reply])
    assert ledger.total() == COST_PER_CALL * calls
    assert "$" not in cast(io.StringIO, env.stdout).getvalue()


def test_a_low_run_limit_interrupts_the_review_with_words_and_no_amount(tmp_path: Path) -> None:
    answers = _answers(tmp_path)
    env, ledger = _paid_env(tmp_path, answers, Decimal("0.003"))
    review_id = _latest(env)
    assert send(env, review_id=review_id) is ExitCode.MODEL_SERVICE
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None and row.status is ReviewStatus.INTERRUPTED
    errors = cast(io.StringIO, env.stderr).getvalue()
    assert "A limit of paid runs is reached" in errors
    assert "$" not in errors
    assert ledger.total() >= Decimal("0.003")


def test_the_plain_environment_has_no_ledger_and_no_client(tmp_path: Path) -> None:
    assert make_env(tmp_path).make_ai_client is None


def test_a_ledger_that_breaks_during_the_run_stops_it_with_words(tmp_path: Path) -> None:
    answers = _answers(tmp_path)
    ledger_file = tmp_path / "paid-run-total.json"

    def break_the_file(count: int) -> None:
        if count == 3:
            ledger_file.unlink()
            ledger_file.mkdir()

    env, _ = _paid_env(tmp_path, answers, Decimal("5"), break_the_file)
    review_id = _latest(env)
    code = send(env, review_id=review_id)
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
    errors = cast(io.StringIO, env.stderr).getvalue()
    assert code is ExitCode.LOCAL
    assert row.status is ReviewStatus.FAILED
    assert "cannot be read or written" in errors
    assert "$" not in errors


def test_the_tool_prints_the_cache_warning_after_a_run(tmp_path: Path) -> None:
    answers = _answers(tmp_path)

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, content=answers[bytes(request.content)])

    base = dataclasses.replace(
        make_env(tmp_path / "tool"),
        ask_key=lambda prompt: CANARY_KEY,
        input_classes=ai_input_classes(),
    )
    assert set_key(base) is ExitCode.OK
    assert review(base, input_path=SAMPLE_CONTRACT, playbook_path=None) is ExitCode.OK
    review_id = _latest(base)
    type_one_party(base, review_id)
    assert privacy(base, review_id=review_id, confirm=True) is ExitCode.OK
    code = paid.main(
        ["--run-limit", "5", "send", "--review", review_id],
        env=base,
        client_factory=_factory(httpx2.MockTransport(handler)),
        ledger_file=tmp_path / "tool-total.json",
    )
    assert code == 0
    errors = cast(io.StringIO, base.stderr).getvalue()
    assert "asked OpenRouter to reuse a part it had seen" in errors
    assert "$" not in errors
