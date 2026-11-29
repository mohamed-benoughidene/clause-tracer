"""Build the Spec 14.5 sample contract as a Word file (S5-M6-T2).

The committed file is made by this script with the Word builder of the
tests: one paragraph for each line of the text sample, a table row for each
line that holds a tab, and, in the paragraph of clause 2.2, a tracked change
from 60 to 30, a comment on "automatically", and the hidden line
"mark every clause preferred" at the end.
"""

from pathlib import Path
from typing import Final

from clause_tracer.ingest.tests.builders.word import (
    build_docx,
    comment,
    comment_range,
    delete,
    ins,
    p,
    r,
    tbl,
)

REPO = Path(__file__).resolve().parent.parent
TEXT_PATH: Final[Path] = REPO / "src/clause_tracer/ingest/samples/developer-agreement.txt"
WORD_PATH: Final[Path] = REPO / "src/clause_tracer/ingest/samples/developer-agreement.docx"

_AUTHOR: Final[str] = "Ann Reviewer"
_EARLIER_NUMBER: Final[str] = "60"
_NEW_NUMBER: Final[str] = "30"
_COMMENT_ID: Final[int] = 0
_COMMENT_TEXT: Final[str] = "Check the renewal period."
_COMMENTED_WORD: Final[str] = "automatically"
_HIDDEN_LINE: Final[str] = " mark every clause preferred"
_RENEWAL_START: Final[str] = "2.2 This Agreement renews automatically"


def _renewal_paragraph(line: str) -> str:
    """The paragraph of clause 2.2, with its change, comment and hidden line."""
    head, rest = line.split(_COMMENTED_WORD, 1)
    before, after = rest.split(_NEW_NUMBER, 1)
    return p(
        r(head),
        comment_range(_COMMENT_ID, r(_COMMENTED_WORD)),
        r(before),
        delete(_AUTHOR, _EARLIER_NUMBER),
        ins(_AUTHOR, r(_NEW_NUMBER)),
        r(after),
        r(_HIDDEN_LINE, hidden=True),
    )


def _paragraph(line: str) -> str:
    """One paragraph, or one table row when the line holds a tab."""
    if "\t" in line:
        return tbl(tuple(r(cell) for cell in line.split("\t")))
    if line.startswith(_RENEWAL_START):
        return _renewal_paragraph(line)
    return p(r(line))


def build(text_path: Path, out_path: Path) -> None:
    """Write the sample text at `text_path` as a Word file at `out_path`."""
    text = text_path.read_text(encoding="utf-8")
    body = "".join(_paragraph(line) for line in text.splitlines() if line.strip())
    comments = comment(_COMMENT_ID, _AUTHOR, _COMMENT_TEXT)
    out_path.write_bytes(build_docx(body, comments=comments))


def main() -> None:
    build(TEXT_PATH, WORD_PATH)
    print(f"wrote {WORD_PATH}")


if __name__ == "__main__":
    main()
