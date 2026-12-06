"""Run the presidio adapter alone: python -m clause_tracer.adapters.presidio."""

from collections.abc import Sequence
from pathlib import Path

from clause_tracer.core import DetectorError

from .config import ENGINE_NAME, IDENTITY, MODEL_NAME, MODEL_VERSION, RECOGNISERS
from .detector import PresidioDetector
from .engine import check_model
from .windows import OVERLAP_CHARS, WINDOW_CHARS

USAGE = "usage: python -m clause_tracer.adapters.presidio [--sample]"
SAMPLE_PATH = Path(__file__).parent.joinpath("samples", "sample.txt")


def _print_identity() -> None:
    print(f"engine: {ENGINE_NAME}")
    print(f"model: {MODEL_NAME} {MODEL_VERSION}")
    print(f"recognisers: {', '.join(RECOGNISERS)}")
    print(f"window: {WINDOW_CHARS} characters, overlap {OVERLAP_CHARS}")
    print(f"identity: {IDENTITY}")


def _print_detector_failed(error: DetectorError) -> None:
    print(f"detector_failed: {error.context.get('reason')}")


def _print_sample_suggestions() -> None:
    text = SAMPLE_PATH.read_text(encoding="utf-8")
    suggestions = PresidioDetector().find(text)
    print(f"suggestions: {len(suggestions)}")
    for suggestion in suggestions:
        print(f"{suggestion.kind.value} {suggestion.span.start} {suggestion.span.end}")


def main(argv: Sequence[str] | None = None) -> int:
    """Print the pinned identity, and with `--sample` the sample's suggestions."""

    arguments = () if argv is None else tuple(argv)
    if arguments not in ((), ("--sample",)):
        print(USAGE)
        return 2
    try:
        check_model()
    except DetectorError as error:
        _print_detector_failed(error)
        return 1
    _print_identity()
    if arguments == ("--sample",):
        try:
            _print_sample_suggestions()
        except DetectorError as error:
            _print_detector_failed(error)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
