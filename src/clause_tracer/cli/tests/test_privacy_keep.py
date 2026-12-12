"""Leaving a row in, and taking it back (S9-M1-T9)."""

from pathlib import Path
from typing import cast

import pytest

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.cli.commands import ListChange, privacy, privacy_items, review
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.pipeline import draft_steps
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.runner import run_steps
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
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
COMPANY = "Acme Ltd"
PARTY = "Zebulon Quillfeather"


def _untick(row: int) -> ListChange:
    return ListChange(action=CorrectionAction.KEEP, kind=None, rows=(row,), name=None)


def _tick(line: int) -> ListChange:
    return ListChange(action=CorrectionAction.RESTORE, kind=None, rows=(line,), name=None)


def _reviewed(tmp_path: Path) -> tuple[CliEnv, ReviewId]:
    source = tmp_path / "case.txt"
    source.write_text(CONTRACT, encoding="utf-8")
    env = make_env(tmp_path)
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


def _party_row(env: CliEnv, review_id: ReviewId) -> int:
    outputs = _outputs(env, review_id)
    document = cast(Document, outputs["read"])
    entities = cast(tuple[PlaceholderEntity, ...], outputs["group"])
    for item in privacy_items(document, entities):
        if PARTY in item.variants:
            return item.row
    raise AssertionError("the party is not a row")


def test_untick_puts_the_name_back(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    assert COMPANY not in _placeholder_text(env, review_id)
    assert privacy(env, review_id=review_id, confirm=False, change=_untick(1)) is ExitCode.OK
    assert COMPANY in _placeholder_text(env, review_id)


def test_untick_saves_one_keep_record(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    privacy(env, review_id=review_id, confirm=False, change=_untick(1))
    saved = _corrections(env, review_id)
    assert len(saved) == 1
    assert decode(saved[0].payload, PrivacyCorrection, part="privacy_correction") == (
        PrivacyCorrection(
            action=CorrectionAction.KEEP,
            kind=PlaceholderKind.COMPANY,
            texts=(COMPANY,),
        )
    )


def test_untick_then_tick_restores_the_list(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    first = _entities(env, review_id)
    privacy(env, review_id=review_id, confirm=False, change=_untick(1))
    privacy(env, review_id=review_id, confirm=False, change=_tick(1))
    assert _entities(env, review_id) == first


def test_bad_row_is_refused(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    with pytest.raises(CommandRefused) as raised:
        privacy(env, review_id=review_id, confirm=False, change=_untick(99))
    assert raised.value.key == "bad_row"
    assert _corrections(env, review_id) == []


def test_bad_kept_row_is_refused(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    with pytest.raises(CommandRefused) as raised:
        privacy(env, review_id=review_id, confirm=False, change=_tick(1))
    assert raised.value.key == "bad_kept_row"
    assert _corrections(env, review_id) == []


def test_keep_party_is_refused(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    type_one_party(env, review_id)
    row = _party_row(env, review_id)
    with pytest.raises(CommandRefused) as raised:
        privacy(env, review_id=review_id, confirm=False, change=_untick(row))
    assert raised.value.key == "keep_party"
    assert _corrections(env, review_id) == []


def test_untick_and_tick_on_a_sent_review_are_refused(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    with open_engine(env) as engine:
        engine.store.set_status(review_id, ReviewStatus.RUNNING, NOW)
        engine.store.set_status(review_id, ReviewStatus.READY_TO_CHECK, NOW)
    for change in (_untick(1), _tick(1)):
        with pytest.raises(CommandRefused) as raised:
            privacy(env, review_id=review_id, confirm=False, change=change)
        assert raised.value.key == "not_a_draft"
