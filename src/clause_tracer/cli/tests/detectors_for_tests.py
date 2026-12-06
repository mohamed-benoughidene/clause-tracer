"""Detector stand-ins for the detector wiring tests (S7-M4-T1)."""

import hashlib
from collections.abc import Callable

from clause_tracer.core import DetectorError, PiiSuggestion


class CountingDetector:
    """A detector that plants an answer and records the hash of each text asked."""

    def __init__(self, suggestions_for: Callable[[str], tuple[PiiSuggestion, ...]]) -> None:
        self._suggestions_for = suggestions_for
        self.digests: list[str] = []

    def find(self, text: str) -> tuple[PiiSuggestion, ...]:
        """Return the planted answer and keep the text's hash, never the text."""

        self.digests.append(hashlib.sha256(text.encode("utf-8")).hexdigest())
        return self._suggestions_for(text)


class FailingDetector:
    """A detector that always fails, so a test can prove nothing asks it."""

    def find(self, text: str) -> tuple[PiiSuggestion, ...]:
        """Raise the error a broken engine gives, with no contract text."""

        raise DetectorError({"reason": "engine_failed", "error": "RuntimeError"})
