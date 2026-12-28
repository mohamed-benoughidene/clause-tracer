"""The names that a new message starts with: To and From (S12D-M4-T7, Spec 4.7).

From is for the party the user picked, To for the other one. A name that is not
sure stays empty (Spec 5). The names never go to the AI (Spec 8.1).
"""

from collections.abc import Sequence

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.core import Document, Party, ReviewId, ReviewStore
from clause_tracer.privacy import find_contact


def first_names(
    store: ReviewStore, review_id: ReviewId, parties: Sequence[Party]
) -> tuple[str | None, str | None]:
    """The To and From names for the first message of a review.

    Input:   the store, the review and its party details.
    Output:  the name for To and the name for From, each None when it is not sure.
             To needs exactly one other party.
    Raises:  StorageCorruptError for a stored document that can't be read.
    Effects: reads the store.
    """

    record = store.load_latest_derived(review_id, "read")
    if record is None:
        return None, None
    document = decode(record.output, Document, part="read")
    left_out = [one.span for one in document.hidden if one.span is not None]
    yours = [party.name for party in parties if party.yours]
    others = [party.name for party in parties if not party.yours]
    to_name = find_contact(document.text, left_out, others[0]) if len(others) == 1 else None
    from_name = find_contact(document.text, left_out, yours[0]) if len(yours) == 1 else None
    return to_name, from_name
