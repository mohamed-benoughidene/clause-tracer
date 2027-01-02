"""The help texts of the starter positions (S10B-M2-T1).

The texts are read from the owner's file and compared with sheet A of the
stage 10b plan, so the test holds the ids and the count only.
"""

import dataclasses
import re
import tomllib
from pathlib import Path
from typing import Any, cast

from clause_tracer.checking.extraction import EXTRACT_PROMPT_HASH
from clause_tracer.cli.pipeline import STARTER_HELP, NoDetector, sent_steps, starter_help
from clause_tracer.cli.starter import load_starter
from clause_tracer.core import Level, NumberRule, Playbook, PositionId, YesNoRule
from clause_tracer.ingest import read_file

PLAN = Path(__file__).parents[4] / "docs" / "plans" / "stage-10b-better-labels.md"
HELP_IDS = ("1", "2", "3", "4", "5", "7a", "7b", "8", "9", "10")


def _sheet_a() -> dict[str, str]:
    """The rows of sheet A of the plan: position id to help text."""

    lines = PLAN.read_text(encoding="utf-8").splitlines()
    start = lines.index("### Sheet A: the help texts")
    end = lines.index("### Sheet B: new words on screen")
    rows: dict[str, str] = {}
    for line in lines[start:end]:
        match = re.match(r"^\| (\S+) \| (.*?) \| (.*) \|$", line)
        if match and match.group(1) not in ("Position", "---"):
            rows[match.group(1)] = match.group(3)
    return rows


def _file_texts() -> dict[str, str]:
    data = tomllib.loads(STARTER_HELP.read_text(encoding="utf-8"))
    return cast(dict[str, str], data["help"])


def _starter() -> Playbook:
    return load_starter()


def test_the_file_holds_the_ten_texts_of_sheet_a() -> None:
    texts = _file_texts()
    assert len(texts) == 10
    assert tuple(sorted(texts)) == tuple(sorted(HELP_IDS))


def test_each_text_is_the_word_of_sheet_a() -> None:
    sheet = _sheet_a()
    for position_id, text in _file_texts().items():
        assert text == sheet[position_id], position_id


def test_position_six_has_no_text() -> None:
    assert "6" not in _file_texts()
    assert "6" not in starter_help(_starter())


def test_the_unchanged_starter_gets_all_ten_texts() -> None:
    helps = starter_help(_starter())
    assert helps == {PositionId(key): text for key, text in _file_texts().items()}


def _replace_position(playbook: Playbook, position_id: str, **changes: Any) -> Playbook:
    positions = tuple(
        dataclasses.replace(position, **changes)
        if position.id == PositionId(position_id)
        else position
        for position in playbook.positions
    )
    return dataclasses.replace(playbook, positions=positions)


def test_a_changed_topic_drops_only_that_text() -> None:
    playbook = _replace_position(_starter(), "1", topic="Days until I'm paid, from delivery")
    helps = starter_help(playbook)
    assert PositionId("1") not in helps
    assert PositionId("2") in helps
    assert len(helps) == 9


def test_a_changed_limit_drops_the_text() -> None:
    starter = _starter()
    position = next(p for p in starter.positions if p.id == PositionId("2"))
    assert isinstance(position.rule, NumberRule)
    rule = dataclasses.replace(position.rule, preferred_limit=position.rule.preferred_limit + 1)
    playbook = _replace_position(starter, "2", rule=rule)
    helps = starter_help(playbook)
    assert PositionId("2") not in helps
    assert PositionId("1") in helps


def test_a_changed_level_sentence_drops_the_text() -> None:
    starter = _starter()
    position = next(p for p in starter.positions if p.id == PositionId("3"))
    assert isinstance(position.rule, YesNoRule)
    rule = dataclasses.replace(position.rule, yes_level=position.rule.no_level)
    playbook = _replace_position(starter, "3", rule=rule)
    assert PositionId("3") not in starter_help(playbook)


def test_a_changed_missing_level_or_why_note_keeps_the_text() -> None:
    playbook = _replace_position(
        _starter(), "4", missing_level=Level.UNSURE, why_note="A new note."
    )
    assert PositionId("4") in starter_help(playbook)


def test_the_extract_and_judge_steps_read_the_help_file() -> None:
    specs = {
        spec.name: spec
        for spec in sent_steps(
            source_name="developer-agreement.txt",
            reader=read_file,
            detector=NoDetector(),
        )
    }
    assert STARTER_HELP in specs["extract"].data_files
    assert STARTER_HELP in specs["judge"].data_files
    assert specs["extract"].prompt_hash == EXTRACT_PROMPT_HASH
