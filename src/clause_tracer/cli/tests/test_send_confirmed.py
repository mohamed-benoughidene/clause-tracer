"""`send` uses only the list that was confirmed last (S9-M1-T12)."""

from pathlib import Path

import pytest

from clause_tracer.cli.commands import ListChange, privacy, review, send
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.cli.tests.steps_for_tests import CountingClient
from clause_tracer.core import (
    CorrectionAction,
    PlaceholderKind,
    RawKind,
    ReviewId,
    ReviewStatus,
)

CONTRACT = (
    "This agreement is made between Acme Ltd and Ottoline Marchetti.\nThe fee is due in 30 days.\n"
)
NAME = "Ottoline Marchetti"


def _add() -> ListChange:
    return ListChange(
        action=CorrectionAction.ADD,
        kind=PlaceholderKind.PERSON,
        rows=(),
        name=None,
    )


def _untick(row: int) -> ListChange:
    return ListChange(action=CorrectionAction.KEEP, kind=None, rows=(row,), name=None)


def _tick(line: int) -> ListChange:
    return ListChange(action=CorrectionAction.RESTORE, kind=None, rows=(line,), name=None)


def _reviewed(tmp_path: Path) -> tuple[CliEnv, ReviewId, CountingClient]:
    source = tmp_path / "case.txt"
    source.write_text(CONTRACT, encoding="utf-8")
    client = CountingClient()
    env = make_env(tmp_path, ai_client=client, read_line=lambda prompt: NAME)
    review(env, input_path=source, playbook_path=None)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[0]
    type_one_party(env, review_id)
    return env, review_id, client


def _request_texts(client: CountingClient) -> str:
    return "\n".join(message.text for request in client.requests for message in request.messages)


def test_a_change_after_confirm_is_refused_with_no_ai_call(tmp_path: Path) -> None:
    env, review_id, client = _reviewed(tmp_path)
    privacy(env, review_id=review_id, confirm=True)
    privacy(env, review_id=review_id, confirm=False, change=_add())
    with pytest.raises(CommandRefused) as raised:
        send(env, review_id=review_id)
    assert raised.value.key == "confirm_stale"
    assert client.requests == []
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.status is ReviewStatus.DRAFT
        assert engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT) == ()


def test_confirm_again_sends_the_new_list(tmp_path: Path) -> None:
    env, review_id, client = _reviewed(tmp_path)
    privacy(env, review_id=review_id, confirm=True)
    privacy(env, review_id=review_id, confirm=False, change=_add())
    with pytest.raises(CommandRefused):
        send(env, review_id=review_id)
    privacy(env, review_id=review_id, confirm=True)
    assert send(env, review_id=review_id) is ExitCode.OK
    texts = _request_texts(client)
    assert NAME not in texts
    assert "Person 1" in texts


def test_the_latest_confirmed_list_wins(tmp_path: Path) -> None:
    env, review_id, client = _reviewed(tmp_path)
    privacy(env, review_id=review_id, confirm=True)
    privacy(env, review_id=review_id, confirm=False, change=_untick(1))
    privacy(env, review_id=review_id, confirm=True)
    privacy(env, review_id=review_id, confirm=False, change=_tick(1))
    privacy(env, review_id=review_id, confirm=True)
    assert send(env, review_id=review_id) is ExitCode.OK
    texts = _request_texts(client)
    assert "Acme Ltd" not in texts
    assert "Company 1" in texts


def test_a_repeated_confirm_keeps_one_record(tmp_path: Path) -> None:
    env, review_id, _client = _reviewed(tmp_path)
    privacy(env, review_id=review_id, confirm=True)
    privacy(env, review_id=review_id, confirm=True)
    with open_engine(env) as engine:
        assert len(engine.store.load_raw(review_id, RawKind.CONFIRMED_PLACEHOLDERS)) == 1
