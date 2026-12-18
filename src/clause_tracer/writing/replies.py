"""The reply model of the rewrite step (system design 15.11)."""

from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class RewriteEdit(BaseModel):
    """One edit: a piece of the clause, copied exactly, and what replaces it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    old: str
    new: str


class RewriteReply(BaseModel):
    """The edits the AI proposes for one clause."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    SCHEMA_VERSION: ClassVar[int] = 1

    edits: list[RewriteEdit]
