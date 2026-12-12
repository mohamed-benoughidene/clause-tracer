"""The placeholder map shapes (system design 3.4, ADR 0008).

PlaceholderText is the only contract text that leaves the computer.
Segments tile both texts, so a quote maps back exactly (section 4.2).
"""

import re
from dataclasses import dataclass

from clause_tracer.core.enums import (
    CorrectionAction,
    DoubtCode,
    PiiSource,
    PlaceholderKind,
    SegmentKind,
)
from clause_tracer.core.wording import Span

_SHA256_HEX = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True, slots=True, kw_only=True)
class Party:
    """Typed party details: raw data, and the first privacy finder."""

    name: str
    address: str | None
    yours: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class PiiSuggestion:
    """What the PiiDetector port and the code finders return."""

    span: Span
    kind: PlaceholderKind
    source: PiiSource


@dataclass(frozen=True, slots=True, kw_only=True)
class DetectorFindings:
    """The raw record of what the detector found in one text (RawKind.DETECTOR_FINDINGS)."""

    schema_version: int
    text_sha256: str
    detector_name: str
    suggestions: tuple[PiiSuggestion, ...]

    def __post_init__(self) -> None:
        # type() check, not isinstance(): bool is a subclass of int, so True must fail.
        is_real_int = type(self.schema_version) is int
        if not is_real_int or self.schema_version != 1:
            raise ValueError("a findings record has schema version 1")
        if _SHA256_HEX.fullmatch(self.text_sha256) is None:
            raise ValueError("text_sha256 is 64 lower-case hex digits")
        if not self.detector_name:
            raise ValueError("detector_name is not empty")


@dataclass(frozen=True, slots=True, kw_only=True)
class Doubt:
    """A place where a finder could not be sure. It never changes what is replaced."""

    span: Span
    code: DoubtCode


@dataclass(frozen=True, slots=True, kw_only=True)
class PrivacyCorrection:
    """One change to the privacy list, saved as a raw record and never edited."""

    action: CorrectionAction
    kind: PlaceholderKind
    texts: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class PlaceholderEntity:
    """One placeholder, such as Person 1, for every variant of one name."""

    id: str
    kind: PlaceholderKind
    number: int
    spans: tuple[Span, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Segment:
    """Tiles both texts, so a quote maps back exactly (section 4.2)."""

    kind: SegmentKind
    sent: Span
    original: Span
    entity_id: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class PlaceholderText:
    """The only contract text that leaves the computer."""

    text: str
    entities: tuple[PlaceholderEntity, ...]
    segments: tuple[Segment, ...]
