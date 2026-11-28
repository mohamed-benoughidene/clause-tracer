"""The page checks of the PDF reader, pure over records (S5-M4-T5)."""

from collections.abc import Sequence

from clause_tracer.ingest._pdf_text import PageText
from clause_tracer.ingest._thresholds import UNDECODABLE_PAGE_RATIO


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
