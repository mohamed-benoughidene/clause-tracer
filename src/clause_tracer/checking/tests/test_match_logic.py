"""Joining the searches and deciding one position (S8-M4-T5)."""

from collections.abc import Mapping
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from clause_tracer.checking.match_logic import decide_position, join_searches
from clause_tracer.core import (
    ClauseId,
    MatchFound,
    MatchUnconfirmed,
    NothingFound,
    PositionId,
)
from clause_tracer.core.tests.owner_tables import (
    OwnerTableError,
    as_bool,
    as_str,
    as_str_tuple,
    load_table,
)

TABLE = Path(__file__).parent / "tables" / "match_logic.toml"
CASE_KEYS = frozenset(
    {
        "id",
        "position_pass",
        "clause_pass",
        "word_hits",
        "answers",
        "expected",
        "clauses",
    }
)
ORDER = tuple(ClauseId(f"c{number}") for number in range(1, 10))
SEARCHES = ("position_pass", "clause_pass")


def _answers(value: object, where: str) -> dict[ClauseId, tuple[bool, ...]]:
    if not isinstance(value, dict):
        raise OwnerTableError(f"{where}: expected a table of answers")
    answers: dict[ClauseId, tuple[bool, ...]] = {}
    for clause, given_answers in value.items():
        if not isinstance(given_answers, list):
            raise OwnerTableError(f"{where}: expected a list of answers for {clause}")
        answers[ClauseId(str(clause))] = tuple(as_bool(item, where) for item in given_answers)
    return answers


def _named(row: Mapping[str, object], key: str, where: str) -> tuple[ClauseId, ...]:
    return tuple(ClauseId(item) for item in as_str_tuple(row[key], where))


def test_match_table() -> None:
    table = load_table(TABLE, case_keys=CASE_KEYS, required=CASE_KEYS)
    for row in table.cases:
        where = f"case {row['id']}"
        candidates = join_searches(
            _named(row, "position_pass", where),
            _named(row, "clause_pass", where),
            _named(row, "word_hits", where),
            order=ORDER,
        )
        answers = _answers(row["answers"], where)
        assert set(answers) == set(candidates.disputed), where
        result = decide_position(
            PositionId("1"),
            agreed=candidates.agreed,
            answers=answers,
            searches=SEARCHES,
            order=ORDER,
        )
        expected = as_str(row["expected"], where)
        clauses = as_str_tuple(row["clauses"], where)
        if expected == "found":
            assert isinstance(result, MatchFound), where
            assert tuple(str(item) for item in result.clause_ids) == clauses, where
        elif expected == "unconfirmed":
            assert isinstance(result, MatchUnconfirmed), where
            assert tuple(str(item) for item in result.clauses_to_read) == clauses, where
        else:
            assert expected == "nothing", where
            assert isinstance(result, NothingFound), where
            assert clauses == (), where
            assert result.searches == SEARCHES, where


def _answers_for(
    disputed: tuple[ClauseId, ...], data: st.DataObject
) -> dict[ClauseId, tuple[bool, ...]]:
    return {
        clause: tuple(data.draw(st.lists(st.booleans(), min_size=1, max_size=2)))
        for clause in disputed
    }


@given(
    position_pass=st.sets(st.sampled_from(ORDER)),
    clause_pass=st.sets(st.sampled_from(ORDER)),
    word_hits=st.sets(st.sampled_from(ORDER)),
    data=st.data(),
)
def test_a_confirmed_clause_is_always_in_the_result(
    position_pass: set[ClauseId],
    clause_pass: set[ClauseId],
    word_hits: set[ClauseId],
    data: st.DataObject,
) -> None:
    candidates = join_searches(
        tuple(position_pass), tuple(clause_pass), tuple(word_hits), order=ORDER
    )
    answers = _answers_for(candidates.disputed, data)
    confirmed = {clause for clause, given in answers.items() if any(given)}
    result = decide_position(
        PositionId("1"),
        agreed=candidates.agreed,
        answers=answers,
        searches=SEARCHES,
        order=ORDER,
    )
    if confirmed:
        assert isinstance(result, MatchFound)
        for clause in confirmed:
            assert clause in result.clause_ids


@given(
    position_pass=st.sets(st.sampled_from(ORDER)),
    clause_pass=st.sets(st.sampled_from(ORDER)),
    word_hits=st.sets(st.sampled_from(ORDER)),
    data=st.data(),
)
def test_nothing_found_only_when_no_search_named_a_clause(
    position_pass: set[ClauseId],
    clause_pass: set[ClauseId],
    word_hits: set[ClauseId],
    data: st.DataObject,
) -> None:
    candidates = join_searches(
        tuple(position_pass), tuple(clause_pass), tuple(word_hits), order=ORDER
    )
    answers = _answers_for(candidates.disputed, data)
    result = decide_position(
        PositionId("1"),
        agreed=candidates.agreed,
        answers=answers,
        searches=SEARCHES,
        order=ORDER,
    )
    no_search_named_a_clause = not position_pass and not clause_pass and not word_hits
    assert isinstance(result, NothingFound) == no_search_named_a_clause
