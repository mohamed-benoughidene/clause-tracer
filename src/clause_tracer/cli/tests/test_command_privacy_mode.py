"""`privacy --private-mode` (S9-M5-T6; Spec 8.2, owner answer Q26)."""

import dataclasses
import io
from pathlib import Path
from typing import cast

import pytest

import clause_tracer.ingest
from clause_tracer.cli.__main__ import main
from clause_tracer.cli.commands import privacy, review
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.core import PrivacyMode, ReviewId, ReviewStatus

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"


def _stdout(env: CliEnv) -> str:
    return cast(io.StringIO, env.stdout).getvalue()


def _draft(
    tmp_path: Path, answers: list[bool], **settings: object
) -> tuple[CliEnv, ReviewId, list[str]]:
    asked: list[str] = []

    def ask(prompt: str) -> bool:
        asked.append(prompt)
        return answers.pop(0)

    env = dataclasses.replace(make_env(tmp_path, settings=settings), ask_yes_no=ask)
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=None)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    return env, review_id, asked


def _mode(env: CliEnv, review_id: ReviewId) -> PrivacyMode:
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        return row.privacy_mode


def test_a_new_review_starts_from_the_settings_default(tmp_path: Path) -> None:
    env, review_id, _ = _draft(tmp_path, [])
    assert _mode(env, review_id) is PrivacyMode.ON


def test_a_default_of_off_is_kept(tmp_path: Path) -> None:
    env, review_id, _ = _draft(tmp_path, [], private_mode_default=False)
    assert _mode(env, review_id) is PrivacyMode.OFF


def test_off_asks_once_and_a_yes_turns_it_off(tmp_path: Path) -> None:
    env, review_id, asked = _draft(tmp_path, [True])
    code = privacy(env, review_id=review_id, confirm=False, private_mode=PrivacyMode.OFF)
    assert code is ExitCode.OK
    assert len(asked) == 1
    assert asked[0].startswith("Turn private mode off for this review?")
    assert _mode(env, review_id) is PrivacyMode.OFF
    assert "Private mode is off for review" in _stdout(env)
    assert "may keep it" in _stdout(env)


def test_anything_but_yes_keeps_it_on(tmp_path: Path) -> None:
    env, review_id, asked = _draft(tmp_path, [False])
    privacy(env, review_id=review_id, confirm=False, private_mode=PrivacyMode.OFF)
    assert len(asked) == 1
    assert _mode(env, review_id) is PrivacyMode.ON
    assert "Private mode is on for review" in _stdout(env)


def test_on_asks_nothing(tmp_path: Path) -> None:
    env, review_id, asked = _draft(tmp_path, [], private_mode_default=False)
    privacy(env, review_id=review_id, confirm=False, private_mode=PrivacyMode.ON)
    assert asked == []
    assert _mode(env, review_id) is PrivacyMode.ON


def test_the_switch_is_for_a_draft_only(tmp_path: Path) -> None:
    env, review_id, _ = _draft(tmp_path, [])
    # A review left running is found as interrupted when an engine opens, so this one is ready.
    with open_engine(env) as engine:
        engine.store.set_status(review_id, ReviewStatus.RUNNING, env.clock.now())
        engine.store.set_status(review_id, ReviewStatus.READY_TO_CHECK, env.clock.now())
    with pytest.raises(CommandRefused) as raised:
        privacy(env, review_id=review_id, confirm=False, private_mode=PrivacyMode.ON)
    assert raised.value.key == "not_a_draft"


def test_the_switch_works_on_an_interrupted_review(tmp_path: Path) -> None:
    env, review_id, asked = _draft(tmp_path, [True])
    with open_engine(env) as engine:
        engine.store.set_status(review_id, ReviewStatus.RUNNING, env.clock.now())
        engine.store.set_status(review_id, ReviewStatus.INTERRUPTED, env.clock.now())
    code = privacy(env, review_id=review_id, confirm=False, private_mode=PrivacyMode.OFF)
    assert code is ExitCode.OK
    assert len(asked) == 1
    assert _mode(env, review_id) is PrivacyMode.OFF


def test_main_passes_the_switch(tmp_path: Path) -> None:
    env, review_id, asked = _draft(tmp_path, [True])
    code = main(["privacy", "--review", str(review_id), "--private-mode", "off"], env=env)
    assert code == 0
    assert _mode(env, review_id) is PrivacyMode.OFF
    assert len(asked) == 1
