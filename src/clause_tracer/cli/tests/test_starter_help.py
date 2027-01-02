"""The help texts of the starter positions (S10B-M2-T1).

The texts are pinned by one SHA-256 over their canonical JSON. A change of a
word changes the digest, so the owner must approve the new digest here.
"""

import dataclasses
import hashlib
import json
import tomllib
from typing import Any, cast

from clause_tracer.checking.extraction import EXTRACT_PROMPT_HASH
from clause_tracer.cli.pipeline import STARTER_HELP, NoDetector, sent_steps, starter_help
from clause_tracer.cli.starter import load_starter
from clause_tracer.core import Level, NumberRule, Playbook, PositionId, YesNoRule
from clause_tracer.ingest import read_file

HELP_IDS = ("1", "2", "3", "4", "5", "7a", "7b", "8", "9", "10")
HELP_SHA256 = "847cf284b85539c81d2229a98081b732dfdd22c79624833b7fc2bca431da369e"


def _file_texts() -> dict[str, str]:
    data = tomllib.loads(STARTER_HELP.read_text(encoding="utf-8"))
    return cast(dict[str, str], data["help"])


def _starter() -> Playbook:
    return load_starter()


def test_the_file_holds_the_ten_texts() -> None:
    texts = _file_texts()
    assert len(texts) == 10
    assert tuple(sorted(texts)) == tuple(sorted(HELP_IDS))


def test_the_texts_are_the_approved_words() -> None:
    canonical = json.dumps(dict(sorted(_file_texts().items())), ensure_ascii=False, sort_keys=True)
    assert hashlib.sha256(canonical.encode("utf-8")).hexdigest() == HELP_SHA256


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
