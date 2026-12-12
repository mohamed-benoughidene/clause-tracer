"""Joining and splitting rows of the privacy list (S9-M1-T10)."""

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

CONTRACT = "Acme Ltd and Beta Corp signed.\nThe fee is due in 30 days.\n"
MIXED = "This agreement is made between Acme Ltd and Zebulon Quillfeather.\n"
PERSON = "Zebulon Quillfeather"


def _same(first: int, second: int) -> ListChange:
    return ListChange(
        action=CorrectionAction.MERGE,
        kind=None,
        rows=(first, second),
        name=None,
    )


def _split(row: int, name: int) -> ListChange:
    return ListChange(
        action=CorrectionAction.SPLIT,
        kind=None,
        rows=(row,),
        name=name,
    )


def _add_person() -> ListChange:
    return ListChange(
        action=CorrectionAction.ADD,
        kind=PlaceholderKind.PERSON,
        rows=(),
        name=None,
    )


def _reviewed(
    tmp_path: Path, *, contract: str = CONTRACT, answer: str = PERSON
) -> tuple[CliEnv, ReviewId]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    source = tmp_path / "case.txt"
    source.write_text(contract, encoding="utf-8")
    env = make_env(tmp_path, read_line=lambda prompt: answer)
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


def _entities(env: CliEnv, review_id: ReviewId) -> tuple[PlaceholderEntity, ...]:
    return cast(tuple[PlaceholderEntity, ...], _outputs(env, review_id)["group"])


def _placeholder_text(env: CliEnv, review_id: ReviewId) -> str:
    outputs = _outputs(env, review_id)
    document = cast(Document, outputs["read"])
    entities = cast(tuple[PlaceholderEntity, ...], outputs["group"])
    return anonymise(document, entities).text


def _corrections(env: CliEnv, review_id: ReviewId) -> list[RawRecord]:
    with open_engine(env) as engine:
        return list(engine.store.load_raw(review_id, RawKind.PRIVACY_CORRECTION))


def test_two_rows_join_into_one_placeholder(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    assert len(_entities(env, review_id)) == 2
    assert privacy(env, review_id=review_id, confirm=False, change=_same(1, 2)) is ExitCode.OK
    entities = _entities(env, review_id)
    assert len(entities) == 1
    assert entities[0].number == 1
    text = _placeholder_text(env, review_id)
    assert "⟦Company 1⟧" in text
    assert "⟦Company 2⟧" not in text
    saved = _corrections(env, review_id)
    assert len(saved) == 1
    assert decode(saved[0].payload, PrivacyCorrection, part="privacy_correction") == (
        PrivacyCorrection(
            action=CorrectionAction.MERGE,
            kind=PlaceholderKind.COMPANY,
            texts=("Acme Ltd", "Beta Corp"),
        )
    )


def test_one_name_leaves_a_row_and_gets_its_own_number(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    first = _entities(env, review_id)
    privacy(env, review_id=review_id, confirm=False, change=_same(1, 2))
    assert privacy(env, review_id=review_id, confirm=False, change=_split(1, 2)) is ExitCode.OK
    entities = _entities(env, review_id)
    assert entities == first
    assert entities[1].number == 2
    saved = _corrections(env, review_id)
    assert decode(saved[-1].payload, PrivacyCorrection, part="privacy_correction") == (
        PrivacyCorrection(
            action=CorrectionAction.SPLIT,
            kind=PlaceholderKind.COMPANY,
            texts=("Beta Corp",),
        )
    )


def test_same_refusals_save_no_record(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    for change, key in (
        (_same(1, 99), "bad_row"),
        (_same(1, 1), "same_row"),
    ):
        with pytest.raises(CommandRefused) as raised:
            privacy(env, review_id=review_id, confirm=False, change=change)
        assert raised.value.key == key
    assert _corrections(env, review_id) == []

    mixed, mixed_id = _reviewed(tmp_path / "mixed", contract=MIXED)
    privacy(mixed, review_id=mixed_id, confirm=False, change=_add_person())
    with pytest.raises(CommandRefused) as raised:
        privacy(mixed, review_id=mixed_id, confirm=False, change=_same(1, 2))
    assert raised.value.key == "same_kind"
    assert len(_corrections(mixed, mixed_id)) == 1


def test_split_refusals_save_no_record(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    for change, key in (
        (_split(99, 1), "bad_row"),
        (_split(1, 2), "bad_variant"),
        (_split(1, 1), "split_one"),
    ):
        with pytest.raises(CommandRefused) as raised:
            privacy(env, review_id=review_id, confirm=False, change=change)
        assert raised.value.key == key
    assert _corrections(env, review_id) == []


def test_same_and_split_on_a_sent_review_are_refused(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    with open_engine(env) as engine:
        engine.store.set_status(review_id, ReviewStatus.RUNNING, NOW)
        engine.store.set_status(review_id, ReviewStatus.READY_TO_CHECK, NOW)
    for change in (_same(1, 2), _split(1, 1)):
        with pytest.raises(CommandRefused) as raised:
            privacy(env, review_id=review_id, confirm=False, change=change)
        assert raised.value.key == "not_a_draft"
