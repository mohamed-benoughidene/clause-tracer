"""Hypothesis strategies for the ingest tests. Not exported from ingest."""

from hypothesis import assume
from hypothesis import strategies as st
from hypothesis.strategies import composite

from clause_tracer.core.tests.strategies import hazard_text
from clause_tracer.ingest._lines import is_blank_text
from clause_tracer.ingest.tests.builders.pdf import BuiltPdf, PageSpec, Text, build_pdf


def is_usable_text(text: str) -> bool:
    """True when a generated text is not blank. A text of only a byte-order mark
    is blank, as `read_pasted_text` treats it."""

    return not is_blank_text(text)


MARKER_PREFIXES: tuple[str, ...] = (
    "",
    "",
    "1. ",
    "2. ",
    "3. ",
    "1.1 ",
    "1.2 ",
    "2.1 ",
    "(a) ",
    "(b) ",
    "(i) ",
    "(ii) ",
    "(A) ",
    "(1) ",
    "a) ",
    "ii) ",
    "Article II ",
    "Clause 3 ",
    "3 ",
    "Background\n",
    "Schedule 1 ",
    "## 1. ",
    "**1.1** ",
)


@composite
def contract_like_text(draw: st.DrawFn) -> str:
    """A short contract-like text over the marker prefixes and hazards."""

    lines = draw(
        st.lists(
            st.tuples(st.sampled_from(MARKER_PREFIXES), hazard_text()),
            min_size=1,
            max_size=12,
        )
    )
    separators = draw(
        st.lists(
            st.sampled_from(["\n", "\n\n", "\r\n"]),
            min_size=len(lines) - 1,
            max_size=len(lines) - 1,
        )
    )

    parts: list[str] = []
    for index, (prefix, body) in enumerate(lines):
        if index > 0:
            parts.append(separators[index - 1])
        parts.append(prefix + body)
    text = "".join(parts)
    assume(is_usable_text(text))
    return text


# The characters Vera draws and PDFium reads back: letters, digits, curly
# quotes and the hyphen. One space separates words and is never inside one.
PDF_CHARACTERS: tuple[str, ...] = (
    *"abcxyzABCXYZ019",
    "‘",
    "’",
    "“",
    "”",
    "-",
)


@composite
def pdf_line_text(draw: st.DrawFn) -> str:
    """A short line of one to three words, separated by one space.

    PDFium drops a second space in a row and a space at the start of a
    line, so a line never holds one: the placed characters and the text
    then agree.
    """

    words = draw(
        st.lists(
            st.text(alphabet=st.sampled_from(PDF_CHARACTERS), min_size=1, max_size=6),
            min_size=1,
            max_size=3,
        )
    )
    return " ".join(words)


@composite
def pdf_pages(draw: st.DrawFn) -> BuiltPdf:
    """One to four pages, one to six lines each, apart and on the page.

    Each line sits on its own baseline, 20 points from the next, and no
    two lines overlap: PDFium drops a second copy of an overlapping glyph
    and joins lines that share a baseline.
    """

    pages: list[PageSpec] = []
    for _page in range(draw(st.integers(min_value=1, max_value=4))):
        top = draw(st.integers(min_value=680, max_value=720))
        lines = draw(st.lists(pdf_line_text(), min_size=1, max_size=6))
        items: list[Text] = []
        for index, line in enumerate(lines):
            x = draw(st.floats(min_value=72.0, max_value=440.0))
            items.append(Text(x=x, baseline=float(top - 20 * index), text=line))
        pages.append(PageSpec(items=tuple(items)))
    return build_pdf(pages)
