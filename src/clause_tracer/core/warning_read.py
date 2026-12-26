"""The user's "Read" mark on one warning of the review (Spec 14.1, stage 12c)."""

from dataclasses import dataclass
from enum import StrEnum


class WarningKind(StrEnum):
    """The three warnings that can change every result (ux-copy 4.7, Read first)."""

    HIDDEN_TEXT = "hidden_text"
    UNLOADED_DOCUMENT = "unloaded_document"
    UNEDITED_STARTER = "unedited_starter"


@dataclass(frozen=True, slots=True, kw_only=True)
class WarningRead:
    """One warning that the user has read. Only an unloaded document has a `name`."""

    kind: WarningKind
    name: str | None

    def __post_init__(self) -> None:
        if (self.kind is WarningKind.UNLOADED_DOCUMENT) is (self.name is None):
            raise ValueError("an unloaded document has a name, and no other warning has one")
