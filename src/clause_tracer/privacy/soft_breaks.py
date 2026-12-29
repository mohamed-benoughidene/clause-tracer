"""A copy of the text in which a soft line break reads as a space (S12D-M4-T8).

A PDF, a Word page or a wrapped paragraph breaks its lines where the page or the
column ends, so a name, a company, an address or an e-mail can run over one
break. A line break is soft when both lines hold text, the next line does not
start a clause, and the first line is long enough to be a full wrapped line
(at least `SHARE_OF_A_FULL_LINE` of the 90th-percentile line length). A soft
break reads as a space. An e-mail address is read across its `@` even in a
short line, so a break beside the `@` or before a dot of the domain reads as
the mark `MARK_FOR_E_MAIL_BREAK`, which keeps the address one word.

The copy has the same length as the text, so every span of the copy is a span
of the text. Each finder reads the copy as well as the text.
"""

import re
from collections.abc import Collection
from typing import Final

SHARE_OF_A_FULL_LINE: Final[float] = 0.6
NINETIETH_PERCENTILE: Final[float] = 0.9
CLAUSE_END_MARKS: Final[tuple[str, ...]] = (".", ":", ";")
SPACE_FOR_BREAK: Final[str] = " "
MARK_FOR_E_MAIL_BREAK: Final[str] = "x"
LINE_BREAK: Final[str] = "\n"
WINDOWS_LINE_END: Final[str] = "\r\n"
OLD_MAC_LINE_END: Final[str] = "\r"
MAIL_BEFORE_DOT_RE: Final[re.Pattern[str]] = re.compile(r"[\w.%+-]+@[\w-]*$")


def plain_line_ends(text: str) -> str:
    """Return the text with each Windows or old Mac line end read as "\\n".

    Input:   one text.
    Output:  a text of the same length: "\\r\\n" becomes " \\n" (the "\\r" is a
             space) and a lone "\\r" becomes "\\n". A text with no "\\r" is unchanged.
    Raises:  nothing.
    Effects: none (T1).
    """

    return text.replace(WINDOWS_LINE_END, " " + LINE_BREAK).replace(OLD_MAC_LINE_END, LINE_BREAK)


def soft_break_copy(text: str, clause_starts: Collection[int]) -> str:
    """Return the text with each soft line break written as one mark.

    Input:   one text, and the offsets where a clause starts.
    Output:  a text of the same length, in which each soft break is a space,
             or the mark of an e-mail break. Other characters are unchanged.
    Raises:  nothing.
    Effects: none (T1).
    """

    lines = text.split(LINE_BREAK)
    wide = _ninetieth_percentile_length([len(line.rstrip()) for line in lines if line.strip()])
    marks = list(text)
    position = 0
    for before, after in zip(lines, lines[1:], strict=False):
        position += len(before)
        mark = _break_mark(before, after, position + 1 in clause_starts, wide)
        if mark is not None:
            marks[position] = mark
        # A "\r\n" leaves one space before the break: an e-mail break marks it too.
        if mark == MARK_FOR_E_MAIL_BREAK and before.endswith(SPACE_FOR_BREAK):
            marks[position - 1] = MARK_FOR_E_MAIL_BREAK
        position += len(LINE_BREAK)
    return "".join(marks)


def _ninetieth_percentile_length(lengths: list[int]) -> int:
    """The 90th-percentile line length, read as the element at 0.9 * count - 1."""

    if not lengths:
        return 0
    ordered = sorted(lengths)
    index = max(int(len(ordered) * NINETIETH_PERCENTILE) - 1, 0)
    return ordered[index]


def _break_mark(before: str, after: str, starts_clause: bool, wide: int) -> str | None:
    """The mark of one line break, or `None` when it is not soft."""

    if starts_clause or not before.strip() or not after.strip():
        return None
    if _is_e_mail_break(before, after):
        return MARK_FOR_E_MAIL_BREAK
    is_full_line = len(before.rstrip()) >= SHARE_OF_A_FULL_LINE * wide
    ends_a_sentence = before.rstrip().endswith(CLAUSE_END_MARKS)
    if is_full_line and not ends_a_sentence:
        return SPACE_FOR_BREAK
    return None


def _is_e_mail_break(before: str, after: str) -> bool:
    """Say whether a break falls beside the `@` of an e-mail or before a dot of its domain.

    The space that stands for a "\\r" before the break is not counted.
    """

    before_text = before.rstrip()
    ends_before_at = before_text.endswith("@")
    starts_at = after.startswith("@")
    starts_domain_dot = after.startswith(".") and MAIL_BEFORE_DOT_RE.search(before_text) is not None
    return ends_before_at or starts_at or starts_domain_dot
