"""The starter playbook file (S6-M5-T2; O-37)."""

import dataclasses
import html
import re
import tomllib
from pathlib import Path

from clause_tracer.cli.starter import STARTER_ID, load_starter
from clause_tracer.core import Playbook, check_playbook
from clause_tracer.core.sample_input import parse_playbook

REPO = Path(__file__).parents[4]
SAMPLE = REPO / "src" / "clause_tracer" / "core" / "samples" / "spec-14-5.toml"
PROTOTYPE = REPO / "prototype" / "starter-preview.html"


def _without_notes(playbook: Playbook) -> Playbook:
    positions = tuple(dataclasses.replace(p, why_note=None) for p in playbook.positions)
    return dataclasses.replace(playbook, positions=positions)


def test_starter_matches_the_sample() -> None:
    data = tomllib.loads(SAMPLE.read_text(encoding="utf-8"))
    sample = parse_playbook(data["playbook"], schema_version=1)
    expected = _without_notes(dataclasses.replace(sample, id=STARTER_ID))
    assert _without_notes(load_starter()) == expected


def test_starter_notes_match_the_prototype() -> None:
    text = PROTOTYPE.read_text(encoding="utf-8")
    notes = tuple(
        html.unescape(note)
        for note in re.findall(r'<span class="why">Why this matters: (.*?)</span>', text)
    )
    assert notes == tuple(position.why_note for position in load_starter().positions)


def test_starter_is_a_starter() -> None:
    starter = load_starter()
    assert starter.starter is True
    assert len(starter.positions) == 11
    assert check_playbook(starter) == ()
