"""The Presidio detector: windows in, spans out, every failure named (ADR 0008)."""

from collections.abc import Sequence

from clause_tracer.core import DetectorError, PiiSuggestion

from .config import IDENTITY
from .engine import WindowAnalyzer, load_engine
from .suggestions import to_suggestions
from .windows import Hit, Window, merge_hits, plan_windows


def _check_coverage(windows: Sequence[Window], length: int) -> None:
    """Raise `DetectorError` unless the windows cover the whole text without a gap."""

    if not windows:
        raise DetectorError({"reason": "not_covered", "windows": 0})
    starts_at_zero = windows[0].start == 0
    ends_at_the_end = windows[-1].end == length
    has_no_gap = all(
        after.start <= before.end for before, after in zip(windows, windows[1:], strict=False)
    )
    covered = starts_at_zero and ends_at_the_end and has_no_gap
    if not covered:
        raise DetectorError({"reason": "not_covered", "windows": len(windows)})


class PresidioDetector:
    """Find people and companies with the pinned engine and return spans only."""

    identity: str = IDENTITY

    def __init__(self, *, analyze: WindowAnalyzer | None = None) -> None:
        self._analyze = analyze

    def find(self, text: str) -> tuple[PiiSuggestion, ...]:
        """Return the suggestions for every window, or raise `DetectorError`.

        The engine loads on the first call that has text, never for an empty
        text. A window is checked to lie inside the text before it is used, and
        a gap between windows is `not_covered`. An engine fault, including a fault
        while the engine loads, is `engine_failed` and holds only its class name,
        never contract text.
        """

        if text == "":
            return ()
        windows = plan_windows(text)
        _check_coverage(windows, len(text))
        found: list[tuple[Window, Sequence[Hit]]] = []
        try:
            if self._analyze is None:
                self._analyze = load_engine()
            analyze = self._analyze
            for window in windows:
                found.append((window, analyze(text[window.start : window.end])))
        except DetectorError:
            raise
        except Exception as error:
            raise DetectorError(
                {"reason": "engine_failed", "error": type(error).__name__}
            ) from None
        try:
            merged = merge_hits(found)
        except ValueError:
            raise DetectorError({"reason": "bad_result"}) from None
        return to_suggestions(merged)
