"""The paid tool (S9-M6-T3)."""

from decimal import Decimal
from pathlib import Path

import pytest

from clause_tracer.cli import paid
from clause_tracer.cli.spend_guard import SpendGuard, SpendLedger
from clause_tracer.cli.tests.env_for_tests import make_env


def test_the_ledger_is_outside_the_repo_in_the_settings_folder() -> None:
    assert paid.ledger_path().name == paid.LEDGER_FILE_NAME
    assert "clause-tracer" in str(paid.ledger_path()).lower().replace(" ", "-")


def test_the_guarded_env_builds_a_guarded_client(tmp_path: Path) -> None:
    env = paid.with_guard(make_env(tmp_path), Decimal("0.25"), SpendLedger(tmp_path / "t.json"))
    assert env.make_ai_client is not None
    assert isinstance(env.make_ai_client(lambda: "sk-or-canary"), SpendGuard)


def test_the_plain_env_keeps_sending_closed(tmp_path: Path) -> None:
    assert make_env(tmp_path).make_ai_client is None


@pytest.mark.parametrize("bad", ["0", "-1", "abc", "nan"])
def test_a_bad_run_limit_is_refused(bad: str) -> None:
    with pytest.raises(SystemExit):
        paid.main(["--run-limit", bad, "list"])


def test_the_run_limit_is_required() -> None:
    with pytest.raises(SystemExit):
        paid.main(["list"])
