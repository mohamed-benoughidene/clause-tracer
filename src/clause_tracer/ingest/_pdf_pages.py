"""The page checks of the PDF reader, pure over records (S5-M4-T5)."""

from collections.abc import Sequence
from typing import Final

from clause_tracer.ingest._pdf_model import CharRecord
from clause_tracer.ingest._pdf_text import PageText
from clause_tracer.ingest._thresholds import SCANNED_MAX_READABLE, UNDECODABLE_PAGE_RATIO


def undecodable_pages(pages: Sequence[PageText]) -> tuple[int, ...]:
    """Return the pages whose unreadable characters are more than one in twenty.

    A character counts when it is not white space and lies in one of the
    page's undecodable spans. A page with no character other than white
    space is never in the result.
    """
    found: list[int] = []
    for number, page in enumerate(pages, start=1):
        unreadable: set[int] = set()
        for span in page.undecodable:
            unreadable.update(range(span.start, span.end))
        total = 0
        bad = 0
        for index, character in enumerate(page.text):
            if character.isspace():
                continue
            total += 1
            if index in unreadable:
                bad += 1
        if total and bad / total > UNDECODABLE_PAGE_RATIO:
            found.append(number)
    return tuple(found)


_INVISIBLE_RENDER_MODE: Final[int] = 3


def readable_count(records: Sequence[CharRecord], page_text: PageText) -> int:
    """Count the characters a reader can read, for the scanned-page rule.

    A character counts when it is not white space, not generated, not in
    an undecodable span, and not drawn in the invisible render mode.
    """
    unreadable: set[int] = set()
    for span in page_text.undecodable:
        unreadable.update(range(span.start, span.end))
    total = 0
    for index, character in enumerate(page_text.text):
        if character.isspace() or index in unreadable:
            continue
        position = page_text.record_of_char[index]
        if position is None:
            continue
        record = records[position]
        if record.generated or record.render_mode == _INVISIBLE_RENDER_MODE:
            continue
        total += 1
    return total


def scanned_pages(readable: Sequence[int], has_image: Sequence[bool]) -> tuple[int, ...]:
    """Return the pages with a picture and fewer than 50 readable characters."""
    return tuple(
        number
        for number, (count, image) in enumerate(zip(readable, has_image, strict=True), start=1)
        if image and count < SCANNED_MAX_READABLE
    )
