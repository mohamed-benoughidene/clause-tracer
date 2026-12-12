"""The `--add` change of the privacy list (S9-M1-T8)."""

import dataclasses
import io
import signal
from pathlib import Path
from typing import cast

import pytest

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.cli.commands import ListChange, privacy, review
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.pipeline import draft_steps
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.runner import run_steps
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.steps_for_tests import NOW, never_cancelled
from clause_tracer.core import (
    CorrectionAction,
    Document,
    PlaceholderEntity,
    PlaceholderKind,
    PrivacyCorrection,
    RawKind,
    RawRecord,
    ReviewId,
    ReviewStatus,
)
from clause_tracer.privacy import anonymise

CONTRACT = (
    "This agreement is made between Acme Ltd and Zebulon Quillfeather.\n"
    "The fee is due in 30 days.\n"
)
NAME = "Zebulon Quillfeather"


def _stdout(env: CliEnv) -> str:
    return cast(io.StringIO, env.stdout).getvalue()


def _add() -> ListChange:
    return ListChange(
        action=CorrectionAction.ADD,
        kind=PlaceholderKind.PERSON,
        rows=(),
        name=None,
    )


def _reviewed(
    tmp_path: Path, *, answer: str = NAME, stdout_is_terminal: bool = True
) -> tuple[CliEnv, ReviewId]:
    source = tmp_path / "case.txt"
    source.write_text(CONTRACT, encoding="utf-8")
    env = make_env(
        tmp_path,
        stdout_is_terminal=stdout_is_terminal,
        read_line=lambda prompt: answer,
    )
    review(env, input_path=source, playbook_path=None)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[0]
    return env, review_id


def _outputs(env: CliEnv, review_id: ReviewId) -> dict[str, object]:
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        return dict(
            run_steps(
                review_id,
                draft_steps(
                    source_name=row.name,
                    reader=env.reader,
                    detector=env.detector,
                ),
                engine.deps,
                never_cancelled,
            )
        )


def _placeholder_text(env: CliEnv, review_id: ReviewId) -> str:
    outputs = _outputs(env, review_id)
    document = cast(Document, outputs["read"])
    entities = cast(tuple[PlaceholderEntity, ...], outputs["group"])
    return anonymise(document, entities).text


def _entities(env: CliEnv, review_id: ReviewId) -> tuple[PlaceholderEntity, ...]:
    return cast(tuple[PlaceholderEntity, ...], _outputs(env, review_id)["group"])


def _corrections(env: CliEnv, review_id: ReviewId) -> list[RawRecord]:
    with open_engine(env) as engine:
        return list(engine.store.load_raw(review_id, RawKind.PRIVACY_CORRECTION))


def test_add_hides_a_name_no_finder_marks(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    assert privacy(env, review_id=review_id, confirm=False, change=_add()) is ExitCode.OK
    assert NAME not in _placeholder_text(env, review_id)
    assert "Replaced in 1 place, as Person" in _stdout(env)


def test_add_empty_is_refused(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path, answer="")
    with pytest.raises(CommandRefused) as raised:
        privacy(env, review_id=review_id, confirm=False, change=_add())
    assert raised.value.key == "add_empty"
    assert _corrections(env, review_id) == []


def test_add_not_found_is_refused(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path, answer="Nobody Here")
    with pytest.raises(CommandRefused) as raised:
        privacy(env, review_id=review_id, confirm=False, change=_add())
    assert raised.value.key == "add_not_found"
    assert _corrections(env, review_id) == []


def test_add_already_is_refused(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    privacy(env, review_id=review_id, confirm=False, change=_add())
    with pytest.raises(CommandRefused) as raised:
        privacy(env, review_id=review_id, confirm=False, change=_add())
    assert raised.value.key == "add_already"
    assert len(_corrections(env, review_id)) == 1


def test_a_change_saves_one_record(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    privacy(env, review_id=review_id, confirm=False, change=_add())
    saved = _corrections(env, review_id)
    assert len(saved) == 1
    assert decode(
        saved[0].payload, PrivacyCorrection, part="privacy_correction"
    ) == PrivacyCorrection(
        action=CorrectionAction.ADD,
        kind=PlaceholderKind.PERSON,
        texts=(NAME,),
    )
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
    assert row is not None
    assert row.last_change == NOW


def test_the_typed_text_reaches_no_log_or_refusal(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path, answer="Nobody Here")
    with pytest.raises(CommandRefused) as raised:
        privacy(env, review_id=review_id, confirm=False, change=_add())
    assert "Nobody Here" not in str(raised.value.values)
    logs = tmp_path / "data" / "logs"
    if logs.exists():
        for path in logs.iterdir():
            assert "Nobody Here" not in path.read_text(encoding="utf-8", errors="replace")


def test_add_on_a_sent_review_is_refused(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    with open_engine(env) as engine:
        engine.store.set_status(review_id, ReviewStatus.RUNNING, NOW)
        engine.store.set_status(review_id, ReviewStatus.READY_TO_CHECK, NOW)
    with pytest.raises(CommandRefused) as raised:
        privacy(env, review_id=review_id, confirm=False, change=_add())
    assert raised.value.key == "not_a_draft"
    assert _corrections(env, review_id) == []


def test_no_change_keeps_the_sample_list(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    before = _entities(env, review_id)
    assert privacy(env, review_id=review_id, confirm=False) is ExitCode.OK
    assert _entities(env, review_id) == before
    assert _corrections(env, review_id) == []
    assert "To replace something the check missed" in _stdout(env)


def test_the_add_question_does_not_catch_ctrl_c(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    seen: list[object] = []

    def ask(prompt: str) -> str | None:
        seen.append(signal.getsignal(signal.SIGINT))
        return NAME

    before = signal.getsignal(signal.SIGINT)
    env = dataclasses.replace(env, catch_ctrl_c=True, read_line=ask)
    assert privacy(env, review_id=review_id, confirm=False, change=_add()) is ExitCode.OK
    assert seen == [before]
    assert signal.getsignal(signal.SIGINT) == before
