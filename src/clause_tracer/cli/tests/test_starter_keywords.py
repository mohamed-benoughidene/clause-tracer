"""The shape of the starter search words (S8-M1-T9).

The test reads the owner's files; it holds no expected words of its own.
"""

import json
import tomllib
from pathlib import Path
from typing import Any, cast

STARTERS = Path(__file__).parent.parent / "starters"
KEYWORDS = STARTERS / "starter_keywords.toml"
PLAYBOOK = STARTERS / "freelancer-v1.ctplaybook"

DROPPED_COMMON_WORDS = (
    "pay",
    "paid",
    "title",
    "cap",
    "credit",
    "publish",
    "promote",
    "assign",
    "assignment",
    "damages",
    "consequential",
    "terminate",
    "termination",
    "within days",
    "licence",
    "license",
    "revert",
    "exclusive",
    "other clients",
    "variation",
    "indemnify",
    "indemnity",
    "publicity",
    "withhold",
    "rounds",
    "hourly rate",
)


def _keywords() -> dict[str, Any]:
    return tomllib.loads(KEYWORDS.read_text(encoding="utf-8"))


def _position_ids() -> set[str]:
    playbook = cast(dict[str, Any], json.loads(PLAYBOOK.read_text(encoding="utf-8")))
    positions = cast(list[dict[str, Any]], playbook["positions"])
    return {cast(str, position["id"]) for position in positions}


def _words() -> dict[str, list[str]]:
    return cast(dict[str, list[str]], _keywords()["words"])


def _weak_words() -> dict[str, list[str]]:
    return cast(dict[str, list[str]], _keywords()["weak_words"])


def test_words_cover_every_starter_position() -> None:
    assert set(_words()) == _position_ids()


def test_weak_words_name_starter_positions() -> None:
    assert set(_weak_words()) <= _position_ids()


def test_words_are_trimmed_lower_case_and_unique() -> None:
    for position_id, words in _words().items():
        assert len(words) == len(set(words)), position_id
        for word in words:
            assert word == word.strip().lower(), (position_id, word)
            assert word != "", position_id
        for weak_word in _weak_words().get(position_id, []):
            assert weak_word not in words, (position_id, weak_word)


def test_no_word_is_a_dropped_common_word() -> None:
    every_word = [word for words in _words().values() for word in words]
    every_word += [word for words in _weak_words().values() for word in words]
    for word in every_word:
        assert word not in DROPPED_COMMON_WORDS, word


def test_words_hold_no_placeholder_marks() -> None:
    every_word = [word for words in _words().values() for word in words]
    every_word += [word for words in _weak_words().values() for word in words]
    for word in every_word:
        assert "⟦" not in word and "⟧" not in word, word
