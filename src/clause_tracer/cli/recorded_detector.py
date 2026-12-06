"""A detector that answers each text once and keeps the answer as a raw record (S7-M4-T1).

A newer model can find different things. Asking again on a resume would
change the list that the user confirmed, so the first answer is raw data and
is kept as it came (D1, I8). The record holds the text's hash, the detector's
name and spans, never the text.
"""

import hashlib
from collections.abc import Callable

from clause_tracer.adapters.storage.codec import decode, encode
from clause_tracer.core import (
    Clock,
    DetectorFindings,
    PiiDetector,
    PiiSuggestion,
    RawKind,
    RawRecord,
    RecordId,
    ReviewId,
    ReviewStore,
)


class RecordedDetector:
    """Ask the inner detector once for a text, then read its answer from the store."""

    def __init__(
        self,
        *,
        inner: PiiDetector,
        name: str,
        store: ReviewStore,
        review_id: ReviewId,
        clock: Clock,
        new_record_id: Callable[[], RecordId],
    ) -> None:
        self._inner = inner
        self._name = name
        self._store = store
        self._review_id = review_id
        self._clock = clock
        self._new_record_id = new_record_id

    def find(self, text: str) -> tuple[PiiSuggestion, ...]:
        """Return the saved findings for this text, or ask the inner detector once.

        Input: the whole text.
        Output: the suggestions in whole-text offsets, the same on every call.
        Raises: DetectorError from the inner detector, with nothing saved.
            StorageCorruptError when a saved findings record is damaged.
        Side effects: saves one `DETECTOR_FINDINGS` record the first time.
        """

        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        for record in reversed(self._store.load_raw(self._review_id, RawKind.DETECTOR_FINDINGS)):
            found = decode(record.payload, DetectorFindings, part="detector_findings")
            if found.text_sha256 == digest:
                return found.suggestions
        suggestions = self._inner.find(text)
        self._store.save_raw(
            RawRecord(
                record_id=self._new_record_id(),
                schema_version=1,
                review_id=self._review_id,
                kind=RawKind.DETECTOR_FINDINGS,
                payload=encode(
                    DetectorFindings(
                        schema_version=1,
                        text_sha256=digest,
                        detector_name=self._name,
                        suggestions=suggestions,
                    )
                ),
                saved_at=self._clock.now(),
            )
        )
        return suggestions
