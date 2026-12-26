"""The practice review: one label wrong on purpose, and only there (S12C-M6-T1)."""

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

from clause_tracer.cli._wiring import new_record_id
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.practice import (
    CONTRACT_PATH,
    PLANTED_POSITION,
    PLANTED_SHOULD_BE,
    PRACTICE_ID,
    RESULTS_PATH,
    open_practice,
)
from clause_tracer.cli.review_parts import ReviewParts, load_review_parts
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.steps_for_tests import NOW
from clause_tracer.core import Level, ReviewStatus, WrittenBy

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
SAMPLE = ROOT / "src" / "clause_tracer" / "ingest" / "samples" / "developer-agreement.txt"


def _recorder(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(str(SCRIPTS))
    path = SCRIPTS / "record_practice_review.py"
    spec = importlib.util.spec_from_file_location("record_practice_review", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def _parts(tmp_path: Path) -> ReviewParts:
    with open_engine(make_env(tmp_path)) as engine:
        assert open_practice(engine.store, NOW, new_record_id) == PRACTICE_ID
        parts = load_review_parts(engine.store, PRACTICE_ID)
    assert parts is not None
    return parts


def test_the_contract_differs_from_the_sample_in_one_clause() -> None:
    sample = SAMPLE.read_text(encoding="utf-8").splitlines()
    practice = CONTRACT_PATH.read_text(encoding="utf-8").splitlines()

    changed = [new for old, new in zip(sample, practice, strict=True) if old != new]
    assert changed == [
        "11.1 The Developer's liability under this Agreement is unlimited. "
        "The Developer must pay every loss the Agency suffers, whatever it costs."
    ]


def test_the_practice_review_opens_with_its_one_wrong_label(tmp_path: Path) -> None:
    parts = _parts(tmp_path)
    label = next(one for one in parts.labels if one.position_id == PLANTED_POSITION)

    assert parts.row.status is ReviewStatus.READY_TO_CHECK
    assert len(parts.labels) == 11
    assert label.level is Level.PREFERRED
    assert label.written_by is WrittenBy.AI
    assert PLANTED_SHOULD_BE is Level.WALK_AWAY


def test_an_open_practice_review_is_not_made_again(tmp_path: Path) -> None:
    with open_engine(make_env(tmp_path)) as engine:
        open_practice(engine.store, NOW, new_record_id)
        engine.store.set_name(PRACTICE_ID, "Mine", NOW)
        open_practice(engine.store, NOW, new_record_id)
        row = engine.store.load_review(PRACTICE_ID)
        assert row is not None and row.name == "Mine"

        engine.store.delete_review(PRACTICE_ID)
        open_practice(engine.store, NOW, new_record_id)
        assert engine.store.list_reviews() == (PRACTICE_ID,)


@pytest.mark.real_model
def test_the_committed_results_are_what_the_recorder_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "results.json"

    _recorder(monkeypatch).record_practice(output)

    assert output.read_bytes() == RESULTS_PATH.read_bytes()


@pytest.mark.real_model
def test_an_honest_reply_gives_walk_away_and_changes_no_other_label(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The error is in one reply of the results file. No code of the app sets it."""

    recorder = _recorder(monkeypatch)
    bodies = recorder.practice_bodies()
    honest = json.loads(bodies["judge__10__1"])
    honest["items"][0]["level"] = "walk_away"
    bodies["judge__10__1"] = json.dumps(honest)
    output = tmp_path / "honest.json"
    recorder.record_practice(output, bodies)
    planted = {one.position_id: one.level for one in _parts(tmp_path / "planted").labels}

    monkeypatch.setattr("clause_tracer.cli.practice.RESULTS_PATH", output)
    levels = {one.position_id: one.level for one in _parts(tmp_path / "honest").labels}

    assert levels == {**planted, PLANTED_POSITION: Level.WALK_AWAY}
