"""Tests for splitting a document after the user's clause fixes (S12A-M3-T2)."""

from pathlib import Path

import pytest

from clause_tracer.core import Clause, ClauseFix, ClauseFixKind, Document
from clause_tracer.ingest import read_pasted_text, split_clauses, split_clauses_with_fixes

SAMPLES = Path(__file__).parent.parent / "samples"
SMALL = "1. One.\n2. Two.\n3. Three.\n"
LEADING = "\n1. One.\n2. Two.\n"


def _sample() -> Document:
    return read_pasted_text((SAMPLES / "developer-agreement.txt").read_text(encoding="utf-8"))


def _small() -> Document:
    return read_pasted_text(SMALL)


def _fixes(text: str, fixes: tuple[ClauseFix, ...]) -> tuple[Clause, ...]:
    return split_clauses_with_fixes(read_pasted_text(text), fixes)


def _starts(text: str) -> tuple[int, ...]:
    return tuple(clause.span.start for clause in split_clauses(read_pasted_text(text)))


def test_no_fixes_give_the_normal_split() -> None:
    document = _sample()

    assert split_clauses_with_fixes(document, ()) == split_clauses(document)


def test_join_merges_a_clause_with_the_one_before() -> None:
    second_start = _starts(SMALL)[1]
    normal = split_clauses(_small())

    joined = _fixes(SMALL, (ClauseFix(kind=ClauseFixKind.JOIN, offset=second_start),))

    assert len(joined) == 2
    assert joined[0].span.start == normal[0].span.start
    assert joined[0].span.end == normal[1].span.end


def test_join_keeps_the_other_clause_ids() -> None:
    second_start = _starts(SMALL)[1]

    joined = _fixes(SMALL, (ClauseFix(kind=ClauseFixKind.JOIN, offset=second_start),))

    assert tuple(str(clause.id) for clause in joined) == ("1", "3")


def test_join_at_the_first_clause_raises() -> None:
    # The leading blank line keeps the first clause start at offset 1.
    with pytest.raises(ValueError, match="the first clause has no clause before it"):
        _fixes(LEADING, (ClauseFix(kind=ClauseFixKind.JOIN, offset=1),))


def test_join_where_no_clause_starts_raises() -> None:
    second_start = _starts(SMALL)[1]

    with pytest.raises(ValueError, match="no clause starts at the offset"):
        _fixes(SMALL, (ClauseFix(kind=ClauseFixKind.JOIN, offset=second_start + 1),))


def test_split_adds_a_clause() -> None:
    second_start = _starts(SMALL)[1]

    split = _fixes(SMALL, (ClauseFix(kind=ClauseFixKind.SPLIT, offset=second_start + 1),))

    assert len(split) == 4


def test_split_at_an_edge_raises() -> None:
    normal = split_clauses(_small())

    for offset in (normal[1].span.start, normal[1].span.end):
        with pytest.raises(ValueError, match="the offset is not inside a clause"):
            _fixes(SMALL, (ClauseFix(kind=ClauseFixKind.SPLIT, offset=offset),))


def test_split_outside_every_clause_raises() -> None:
    with pytest.raises(ValueError, match="the offset is not inside a clause"):
        _fixes(SMALL, (ClauseFix(kind=ClauseFixKind.SPLIT, offset=len(SMALL) + 5),))


def test_fixes_replay_in_order() -> None:
    second_start = _starts(SMALL)[1]
    offset = second_start + 1

    fixed = _fixes(
        SMALL,
        (
            ClauseFix(kind=ClauseFixKind.SPLIT, offset=offset),
            ClauseFix(kind=ClauseFixKind.JOIN, offset=offset),
        ),
    )

    assert fixed == split_clauses(_small())


def test_same_fixes_give_the_same_ids() -> None:
    second_start = _starts(SMALL)[1]
    fixes = (ClauseFix(kind=ClauseFixKind.SPLIT, offset=second_start + 1),)

    first = _fixes(SMALL, fixes)
    second = _fixes(SMALL, fixes)

    assert tuple(str(clause.id) for clause in first) == tuple(str(clause.id) for clause in second)


def test_sentences_cover_the_new_clauses() -> None:
    second_start = _starts(SMALL)[1]

    split = _fixes(SMALL, (ClauseFix(kind=ClauseFixKind.SPLIT, offset=second_start + 1),))

    for clause in split:
        sentences = clause.sentences
        assert sentences[0].span.start == clause.span.start
        assert sentences[-1].span.end == clause.span.end
        for before, after in zip(sentences, sentences[1:], strict=False):
            assert before.span.end == after.span.start


def test_a_split_inside_a_heading_leaves_no_heading() -> None:
    text = "1. Term and end\n1.1 One.\n"
    first, second, _ = _fixes(text, (ClauseFix(kind=ClauseFixKind.SPLIT, offset=8),))

    assert split_clauses(read_pasted_text(text))[0].heading == "Term and end"
    assert (first.number, first.heading, second.heading) == ("1", None, None)


OPENING = (
    "This Agreement is made between Brightline Studio Ltd and Karim Benali on 1 March.\n\n"
    "1. Fees\n1.1 The Agency pays each month.\n1.2 The Agency repays costs.\n"
)


def test_join_of_the_first_start_joins_the_opening_text() -> None:
    first_start = _starts(OPENING)[1]

    joined = _fixes(OPENING, (ClauseFix(kind=ClauseFixKind.JOIN, offset=first_start),))

    assert tuple(str(clause.id) for clause in joined) == ("p1", "1.1", "1.2")
    assert joined[0].number is None
    assert joined[0].span.start == 0
    assert joined[0].span.end == _starts(OPENING)[2]
    assert "Karim Benali" in OPENING[: joined[0].span.end]


def test_join_of_the_only_start_gives_one_clause_for_the_whole_text() -> None:
    text = "Opening text only.\n1. Fees\n"
    only_start = _starts(text)[1]

    joined = _fixes(text, (ClauseFix(kind=ClauseFixKind.JOIN, offset=only_start),))

    assert len(joined) == 1
    assert (joined[0].span.start, joined[0].span.end) == (0, len(text))
    assert joined[0].number is None


def test_split_in_the_opening_text_adds_a_manual_start_before_the_others() -> None:
    split = _fixes(OPENING, (ClauseFix(kind=ClauseFixKind.SPLIT, offset=5),))

    assert len(split) == 5
    opening, added = split[0], split[1]
    assert (opening.span.start, opening.span.end) == (0, 5)
    assert (added.id, added.span.start, added.level) == ("manual-5", 5, 1)
    assert added.number is None
    assert added.parent_id is None
    assert added.numbering_source == "manual"


def test_split_then_join_in_the_opening_text_gives_the_normal_split() -> None:
    fixed = _fixes(
        OPENING,
        (
            ClauseFix(kind=ClauseFixKind.SPLIT, offset=5),
            ClauseFix(kind=ClauseFixKind.JOIN, offset=5),
        ),
    )

    assert fixed == split_clauses(read_pasted_text(OPENING))


def test_a_join_after_the_first_join_joins_the_next_clause() -> None:
    first_start, second_start = _starts(OPENING)[1:3]

    fixed = _fixes(
        OPENING,
        (
            ClauseFix(kind=ClauseFixKind.JOIN, offset=first_start),
            ClauseFix(kind=ClauseFixKind.JOIN, offset=second_start),
        ),
    )

    assert tuple(str(clause.id) for clause in fixed) == ("p1", "1.2")
    assert fixed[0].span.end == _starts(OPENING)[3]


def test_join_of_the_first_start_with_only_spaces_before_it_raises() -> None:
    text = "  \n\t\n1. Fees\n1.1 The Agency pays each month.\n"
    first_start = text.index("1. Fees")

    with pytest.raises(ValueError, match="the first clause has no clause before it"):
        _fixes(text, (ClauseFix(kind=ClauseFixKind.JOIN, offset=first_start),))
