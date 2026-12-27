"""The name gate of a rewrite (S11-M3-T4)."""

from pathlib import Path

import clause_tracer.ingest
from clause_tracer.cli.rewrite_gate import GateClear, GateNeedsConfirmation, gate_text
from clause_tracer.core import (
    FakePiiDetector,
    PiiSource,
    PiiSuggestion,
    PlaceholderEntity,
    PlaceholderKind,
    Span,
)
from clause_tracer.ingest import read_pasted_text
from clause_tracer.privacy import anonymise

SAMPLE = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
NAME = "Brightline Studio"


def _outputs() -> dict[str, object]:
    text = SAMPLE.read_text(encoding="utf-8")
    document = read_pasted_text(text)
    # Every occurrence is a span, as the finder gives them in a review (S12D-M4-T5).
    spans = tuple(
        Span(start=start, end=start + len(NAME))
        for start in (index for index in range(len(text)) if text.startswith(NAME, index))
    )
    entity = PlaceholderEntity(
        id="e1",
        kind=PlaceholderKind.COMPANY,
        number=1,
        spans=spans,
    )
    return {"read": document, "anonymise": anonymise(document, (entity,))}


def test_a_known_name_is_replaced() -> None:
    result = gate_text(
        text=f"Make it better for {NAME}.",
        outputs=_outputs(),
        parties=(),
        detector=FakePiiDetector({}),
    )
    assert result == GateClear(text="Make it better for ⟦Company 1⟧.")


def test_a_new_email_needs_confirmation() -> None:
    result = gate_text(
        text="Send it to new@example.org.",
        outputs=_outputs(),
        parties=(),
        detector=FakePiiDetector({}),
    )
    assert isinstance(result, GateNeedsConfirmation)
    assert len(result.items) == 1
    item = result.items[0]
    assert item.span.start == len("Send it to ")
    assert item.span.end == len("Send it to new@example.org")


def test_a_new_name_found_by_the_detector_needs_confirmation() -> None:
    text = "The Zorblax will pay."
    start = text.index("Zorblax")
    planted = PiiSuggestion(
        span=Span(start=start, end=start + len("Zorblax")),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    result = gate_text(
        text=text,
        outputs=_outputs(),
        parties=(),
        detector=FakePiiDetector({text: (planted,)}),
    )
    assert isinstance(result, GateNeedsConfirmation)
    assert result.items == (planted,)


def test_an_empty_text_is_clear() -> None:
    for text in ("", "  "):
        assert gate_text(
            text=text,
            outputs=_outputs(),
            parties=(),
            detector=FakePiiDetector({}),
        ) == GateClear(text=text)


class RecordingDetector:
    """A detector that keeps every text it is given."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    def find(self, text: str) -> tuple[PiiSuggestion, ...]:
        self.seen.append(text)
        return ()


def test_the_detector_sees_only_hidden_text() -> None:
    detector = RecordingDetector()
    gate_text(
        text=f"Make it better for {NAME}.",
        outputs=_outputs(),
        parties=(),
        detector=detector,
    )
    assert detector.seen == ["Make it better for ⟦Company 1⟧."]
    assert all(NAME not in text for text in detector.seen)
