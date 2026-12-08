"""The reply models of the checking steps (S8-M2-T3).

Every reply model is a strict, frozen Pydantic model that forbids extra
fields. The registry below is filled by M4 to M6; the schema test builds
each one.
"""

from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class PositionPassReply(BaseModel):
    """The clause ids that concern one position."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    SCHEMA_VERSION: ClassVar[int] = 1

    clause_ids: list[str]


class ClausePassItem(BaseModel):
    """One clause of a batch: the positions it concerns, and whether it
    names the governing law."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    clause_id: str
    position_ids: list[str]
    names_governing_law: bool


class ClausePassReply(BaseModel):
    """One batch of clauses, each with the positions it concerns."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    SCHEMA_VERSION: ClassVar[int] = 1

    clauses: list[ClausePassItem]


class PairReply(BaseModel):
    """The answer to one pair check: does the clause concern the position?"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    SCHEMA_VERSION: ClassVar[int] = 1

    answer: bool


REPLY_MODELS: tuple[type[BaseModel], ...] = (PositionPassReply, ClausePassReply, PairReply)
