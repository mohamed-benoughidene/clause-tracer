"""The word search over the wide fold (S8-M4-T4)."""

import re
import tomllib
from pathlib import Path

from clause_tracer.checking.word_search import WordList, word_hits
from clause_tracer.core import ClauseId, PositionId
from clause_tracer.core.tests.owner_tables import load_table

PACKAGE = Path(__file__).parent.parent.parent
KEYWORDS = PACKAGE / "cli" / "starters" / "starter_keywords.toml"
SAMPLE = PACKAGE / "ingest" / "samples" / "developer-agreement.txt"
TABLE = Path(__file__).parent / "tables" / "word_hits.toml"
CASE_KEYS = frozenset({"id", "position", "clauses"})
_CLAUSE_START = re.compile(r"^(\d+(?:\.\d+)?)\.?\s+(.*)$")


def _clauses(*texts: str) -> tuple[tuple[ClauseId, str], ...]:
    return tuple((ClauseId(f"c{index}"), text) for index, text in enumerate(texts, start=1))


def _starter_lists() -> dict[PositionId, WordList]:
    data = tomllib.loads(KEYWORDS.read_text(encoding="utf-8"))
    words = data["words"]
    weak = data["weak_words"]
    return {
        PositionId(position): WordList(
            words=tuple(words[position]),
            weak_words=tuple(weak.get(position, ())),
        )
        for position in words
    }


def _sample_clauses() -> tuple[tuple[ClauseId, str], ...]:
    """The main-body clauses of the Spec 14.5 sample, by clause number.

    The sample text is read as data. This keeps `checking` independent of
    `ingest`, whose splitter is not imported here.
    """

    clauses: list[tuple[ClauseId, str]] = []
    current_id: ClauseId | None = None
    current: list[str] = []
    for line in SAMPLE.read_text(encoding="utf-8").splitlines():
        if line.startswith("Signed for and on behalf"):
            break
        start = _CLAUSE_START.match(line)
        if start:
            if current_id is not None:
                clauses.append((current_id, " ".join(current)))
            current_id = ClauseId(start.group(1))
            current = [start.group(2)]
        elif current_id is not None and line.strip():
            current.append(line.strip())
    if current_id is not None:
        clauses.append((current_id, " ".join(current)))
    return tuple(clauses)


def test_whole_word_only() -> None:
    clauses = _clauses("The late feed is charged each month.")
    lists = {PositionId("3"): WordList(words=("late fee",), weak_words=())}
    assert word_hits(clauses, lists) == {PositionId("3"): ()}


def test_case_and_curly_apostrophe_fold() -> None:
    clauses = _clauses("THE DEVELOPER’S work belongs to the Agency.")
    lists = {PositionId("7a"): WordList(words=("Developer's",), weak_words=())}
    assert word_hits(clauses, lists) == {PositionId("7a"): (ClauseId("c1"),)}


def test_a_phrase_matches_across_one_space_run() -> None:
    clauses = _clauses("A late \t\n fee applies.")
    lists = {PositionId("3"): WordList(words=("late fee",), weak_words=())}
    assert word_hits(clauses, lists) == {PositionId("3"): (ClauseId("c1"),)}


def test_weak_word_alone_is_not_a_hit() -> None:
    clauses = _clauses("The full payment is due now.")
    lists = {
        PositionId("7b"): WordList(words=("invoice",), weak_words=("full payment",)),
    }
    assert word_hits(clauses, lists) == {PositionId("7b"): ()}


def test_weak_word_with_another_word_is_a_hit() -> None:
    clauses = _clauses("The full payment needs an invoice.")
    lists = {
        PositionId("7b"): WordList(words=("invoice",), weak_words=("full payment",)),
    }
    assert word_hits(clauses, lists) == {PositionId("7b"): (ClauseId("c1"),)}


def test_no_list_means_no_key() -> None:
    clauses = _clauses("An invoice is sent.")
    lists = {PositionId("1"): WordList(words=("invoice",), weak_words=())}
    hits = word_hits(clauses, lists)
    assert PositionId("2") not in hits
    assert hits == {PositionId("1"): (ClauseId("c1"),)}


def test_clause_order_is_kept() -> None:
    clauses = _clauses("No match here.", "An invoice.", "Another invoice.")
    lists = {PositionId("1"): WordList(words=("invoice",), weak_words=())}
    assert word_hits(clauses, lists) == {
        PositionId("1"): (ClauseId("c2"), ClauseId("c3")),
    }


def test_sample_contract_hits() -> None:
    table = load_table(TABLE, case_keys=CASE_KEYS, required=CASE_KEYS)
    hits = word_hits(_sample_clauses(), _starter_lists())
    for row in table.cases:
        position = PositionId(str(row["position"]))
        clause_numbers = row["clauses"]
        assert isinstance(clause_numbers, list)
        expected = tuple(ClauseId(str(number)) for number in clause_numbers)
        assert hits[position] == expected, row["id"]
    empty = {position for position, clause_ids in hits.items() if not clause_ids}
    assert empty == {PositionId("3"), PositionId("7b"), PositionId("8")}
