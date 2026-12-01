"""A changed file ends as a document or a named input error (S5-M6-T4).

The seeds are five Word files built with the `word` helpers, the committed Word
sample, four built PDF files and the committed PDF sample. Each example changes
one seed by one operation and reads it in a real child with a 20-second limit,
so a change that the readers cannot handle must end as an `InputError`.
"""

from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis.strategies import (
    SearchStrategy,
    binary,
    integers,
    lists,
    one_of,
    sampled_from,
    tuples,
)

from clause_tracer.cli.child_runner import ChildLimits, read_file_in_child
from clause_tracer.core import EmptyInputError, InputError, UnreadableFileError
from clause_tracer.ingest.tests.builders.pdf import (
    header_footer_pages,
    hidden_layer_page,
    plain_page,
    white_text_page,
)
from clause_tracer.ingest.tests.builders.word import (
    build_docx,
    comment,
    comment_range,
    delete,
    hidden_run_docx,
    ins,
    p,
    r,
)

SAMPLES: Final[Path] = (
    Path(__file__).resolve().parents[1] / "src" / "clause_tracer" / "ingest" / "samples"
)
NUMBERING: Final[str] = (
    '<w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/>'
    '<w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/></w:lvl></w:abstractNum>'
    '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'
)
_FLIP: Final[int] = 0xFF
_MAX_FLIPPED: Final[int] = 8

WORD_SEEDS: Final[tuple[tuple[str, bytes], ...]] = (
    (
        "numbered_comment.docx",
        build_docx(
            p(r("Payment is due."), num=(1, 0))
            + p(comment_range(0, r("Notice is 30 days.")), num=(1, 0)),
            numbering=NUMBERING,
            comments=comment(0, "Ann", "check"),
        ),
    ),
    (
        "tracked_change.docx",
        build_docx(
            p(r("Notice is "), delete("Ann", "60", id=1), ins("Ann", r("30"), id=2), r(" days."))
        ),
    ),
    (
        "footnote.docx",
        build_docx(
            p(r("Text"), '<w:r><w:footnoteReference w:id="2"/></w:r>'),
            footnotes='<w:footnote w:id="2">' + p(r("See clause 4")) + "</w:footnote>",
        ),
    ),
    (
        "header.docx",
        build_docx(
            p(r("A")) + '<w:sectPr><w:headerReference w:type="default" r:id="rId1"/></w:sectPr>',
            headers={"header1.xml": p(r("Head"))},
        ),
    ),
    ("hidden_run.docx", hidden_run_docx()),
    ("developer-agreement.docx", (SAMPLES / "developer-agreement.docx").read_bytes()),
)

PDF_SEEDS: Final[tuple[tuple[str, bytes], ...]] = (
    ("plain_page.pdf", plain_page(("Hello",)).data),
    ("header_footer.pdf", header_footer_pages(3).data),
    ("hidden_layer.pdf", hidden_layer_page().data),
    ("white_text.pdf", white_text_page().data),
    ("developer-agreement.pdf", (SAMPLES / "developer-agreement.pdf").read_bytes()),
)

ALL_SEEDS: Final[tuple[tuple[str, bytes], ...]] = WORD_SEEDS + PDF_SEEDS


def mutations(data: bytes) -> SearchStrategy[bytes]:
    """Return a changed copy of `data`.

    Input:   the bytes of one file.
    Output:  a strategy that draws a copy of `data` with one change: one to
             eight distinct bytes inverted, the bytes after a drawn length, a
             drawn slice removed, or drawn bytes put at a drawn position. The
             copy is never the same as `data`.
    Effects: none.
    """
    if not data:
        return binary(min_size=1)
    length = len(data)

    def flipped(positions: list[int]) -> bytes:
        changed = bytearray(data)
        for position in positions:
            changed[position] ^= _FLIP
        return bytes(changed)

    flip = lists(
        integers(min_value=0, max_value=length - 1),
        min_size=1,
        max_size=min(_MAX_FLIPPED, length),
        unique=True,
    ).map(flipped)
    truncate = integers(min_value=0, max_value=length - 1).map(lambda end: data[:end])
    cut_out = tuples(
        integers(min_value=0, max_value=length - 1),
        integers(min_value=1, max_value=length),
    ).map(lambda drawn: data[: drawn[0]] + data[drawn[0] + drawn[1] :])
    insert = tuples(integers(min_value=0, max_value=length), binary(min_size=1)).map(
        lambda drawn: data[: drawn[0]] + drawn[1] + data[drawn[0] :]
    )
    return one_of(flip, truncate, cut_out, insert)


def word_cases() -> SearchStrategy[tuple[str, bytes]]:
    """Draw one Word seed and one change of its bytes."""
    return sampled_from(WORD_SEEDS).flatmap(
        lambda seed: mutations(seed[1]).map(lambda mutated: (seed[0], mutated))
    )


def pdf_cases() -> SearchStrategy[tuple[str, bytes]]:
    """Draw one PDF seed and one change of its bytes."""
    return sampled_from(PDF_SEEDS).flatmap(
        lambda seed: mutations(seed[1]).map(lambda mutated: (seed[0], mutated))
    )


def check_reader_error(name: str, error: InputError) -> None:
    """Fail when the child reports a reader bug in place of a named error.

    Input:   the file name of the seed and the error that the child reported.
    Raises:  AssertionError, with the name and the context of the error, when
             the reason is `child_crashed` or `child_reply_invalid`.
    Effects: none.
    """
    status = error.context.get("reason")
    is_reader_bug = status in {"child_crashed", "child_reply_invalid"}
    if is_reader_bug:
        raise AssertionError(f"{name} ended as {status}: {dict(error.context)}")


@given(data=word_cases())
def test_word_mutation_always_ends_cleanly(data: tuple[str, bytes]) -> None:
    """A changed Word file gives a document with no glyphs, or an input error."""
    name, mutated = data
    try:
        document = read_file_in_child(mutated, name=name, limits=ChildLimits(timeout_s=20.0))
    except InputError as error:
        check_reader_error(name, error)
        return

    assert len(document.char_map) in (0, len(document.text))
    assert len(document.char_map) == 0


@given(data=pdf_cases())
def test_pdf_mutation_always_ends_cleanly(data: tuple[str, bytes]) -> None:
    """A changed PDF file gives a document whose char_map matches its text, or an input error."""
    name, mutated = data
    try:
        document = read_file_in_child(mutated, name=name, limits=ChildLimits(timeout_s=20.0))
    except InputError as error:
        check_reader_error(name, error)
        return

    assert len(document.char_map) in (0, len(document.text))


@pytest.mark.parametrize("seed", ALL_SEEDS, ids=[name for name, _data in ALL_SEEDS])
def test_mutations_change_the_bytes(seed: tuple[str, bytes]) -> None:
    """No mutation gives the seed back."""
    name, data = seed

    @given(mutated=mutations(data))
    def check(mutated: bytes) -> None:
        assert mutated != data, f"{name} came back unchanged"

    check()


def test_reader_crash_fails_the_property() -> None:
    """A crashed child and an unusable reply are reader bugs, not named errors."""
    with pytest.raises(AssertionError):
        check_reader_error(
            "a.docx", UnreadableFileError({"reason": "child_crashed", "exit_code": 1})
        )
    with pytest.raises(AssertionError):
        check_reader_error("a.pdf", UnreadableFileError({"reason": "child_reply_invalid"}))
    check_reader_error("a.docx", UnreadableFileError({"reason": "zip_invalid"}))
    check_reader_error("a.pdf", EmptyInputError())
