"""The strict reply parser (S8-M2-T2; Spec 6.2 "Retries").

A reply is untrusted text from a model. Nothing is coerced: the JSON is
read exactly as sent, duplicate keys and non-finite numbers are refused,
and the Pydantic model checks the value strictly. A bad reply gives one
reason, never an exception (Constitution D4).
"""

import json
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel


class ReplyProblem(StrEnum):
    """Why a reply was refused. A message holds the reason only."""

    NOT_JSON = "not_json"
    DUPLICATE_KEY = "duplicate_key"
    NOT_A_NUMBER = "not_a_number"
    WRONG_SHAPE = "wrong_shape"
    EMPTY = "empty"


@dataclass(frozen=True, slots=True, kw_only=True)
class ReplyParsed[M: BaseModel]:
    """A reply that passed every check, as the model's own value."""

    value: M


@dataclass(frozen=True, slots=True, kw_only=True)
class ReplyRefused:
    """A reply that was refused, with the one reason."""

    problem: ReplyProblem


class _DuplicateKey(ValueError):
    """A JSON object named the same key twice."""


class _NotANumber(ValueError):
    """A JSON constant such as NaN or Infinity."""


def _no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateKey
        result[key] = value
    return result


def _refuse_constant(_name: str) -> object:
    raise _NotANumber


def parse_reply[M: BaseModel](model: type[M], text: str) -> ReplyParsed[M] | ReplyRefused:
    """Read one reply strictly, or say why it was refused. Never raises."""

    if not text.strip():
        return ReplyRefused(problem=ReplyProblem.EMPTY)
    try:
        value = json.loads(
            text,
            object_pairs_hook=_no_duplicate_keys,
            parse_constant=_refuse_constant,
        )
    except _DuplicateKey:
        return ReplyRefused(problem=ReplyProblem.DUPLICATE_KEY)
    except _NotANumber:
        return ReplyRefused(problem=ReplyProblem.NOT_A_NUMBER)
    except (json.JSONDecodeError, RecursionError):
        return ReplyRefused(problem=ReplyProblem.NOT_JSON)
    try:
        parsed = model.model_validate(value, strict=True)
    except ValueError:
        return ReplyRefused(problem=ReplyProblem.WRONG_SHAPE)
    return ReplyParsed(value=parsed)
