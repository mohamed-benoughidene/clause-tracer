"""The pattern finders across line breaks and other white space.

A PDF breaks a line wherever the page ends, and a Word file often holds a
non-breaking space. Neither may leave a number readable.

The first test reads the owner's `patterns` rows of `finders.toml` and only
changes their spaces, so it needs no new expected answer (Constitution T11).
"""

from collections.abc import Mapping
from typing import Final

import pytest

from clause_tracer.privacy.patterns import find_patterns
from clause_tracer.privacy.tests.test_finder_tables import FINDER_TABLE

PATTERN_ROWS: Final[tuple[Mapping[str, object], ...]] = tuple(
    row for row in FINDER_TABLE.cases if row["finder"] == "patterns"
)
GAPS: Final[Mapping[str, str]] = {
    "line-break": "\n",
    "line-break-and-indent": "\n    ",
    "non-breaking-space": " ",
    "two-spaces": "  ",
}


def _values(text: str) -> set[tuple[str, str]]:
    """Each hit as (value with single spaces, kind)."""

    return {
        (" ".join(text[hit.span.start : hit.span.end].split()), hit.kind.value)
        for hit in find_patterns(text)
    }


@pytest.mark.parametrize("gap", GAPS.values(), ids=GAPS.keys())
def test_the_table_values_survive_other_white_space(gap: str) -> None:
    for row in PATTERN_ROWS:
        text = str(row["text"])

        assert _values(text.replace(" ", gap)) == _values(text), row["id"]


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("with company\nnumber 09876543, whose", "09876543"),
        ("company number\n09876543.", "09876543"),
        ("registered\nno. 09876543", "09876543"),
        ("company number 098\n76543.", "098\n76543"),
        ("account\nnumber 12345678", "12345678"),
        ("account number\n12345678", "12345678"),
        ("sort\ncode 12-34-56", "12-34-56"),
        ("sort code 12-\n34-56", "12-\n34-56"),
        ("Call +44 113 496\n0000 now.", "+44 113 496\n0000"),
        ("Pay GB29 NWBK 6016\n1331 9268 19 today.", "GB29 NWBK 6016\n1331 9268 19"),
        ("Pay GB29 NWBK 6016 1331 9268\n19.", "GB29 NWBK 6016 1331 9268\n19"),
        ("Pay GB29 NWBK 6016 1331 9268\n19 The fee", "GB29 NWBK 6016 1331 9268\n19"),
        ("sort code 12-34-\n56.", "12-34-\n56"),
        ("NINO AB 12 34\n56 C", "AB 12 34\n56 C"),
        ("IBAN GB29 NWBK 6016\n1331 9268 19\n3. Fees", "GB29 NWBK 6016\n1331 9268 19"),
    ],
)
def test_finds_a_value_across_a_line_break(text: str, value: str) -> None:
    hits = [text[hit.span.start : hit.span.end] for hit in find_patterns(text)]

    assert hits == [value]


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("company number 09876543\n3 The Services", "09876543"),
        ("company number 09876543\n3. The Services", "09876543"),
        ("company number 09876543\n3.1 The Developer", "09876543"),
        ("Call +44 113 496 0000\n\n2) Payment", "+44 113 496 0000"),
    ],
)
def test_a_value_stops_before_the_next_clause_number(text: str, value: str) -> None:
    hits = [text[hit.span.start : hit.span.end] for hit in find_patterns(text)]

    assert hits == [value]
