"""Reading and checking the params of a request (S12A-M3-T4).

Input:   the params object of one request.
Output:  one value, or a `Fault` with the code of bad params.
Effects: none.
"""

import re
from collections.abc import Mapping

from clause_tracer.cli.serve.wire import FRAMING_BAD_PARAMS, Fault
from clause_tracer.core import ReviewId

_REVIEW_ID = re.compile(r"[0-9a-f]{32}")


def need_str(params: Mapping[str, object], key: str) -> str:
    """One required string, or a fault that names the field."""

    value = params.get(key)
    if not isinstance(value, str):
        raise Fault(FRAMING_BAD_PARAMS, {"field": key})
    return value


def need_review_id(params: Mapping[str, object], key: str = "review_id") -> ReviewId:
    """The review id of the request: 32 lowercase hex characters."""

    value = need_str(params, key)
    if _REVIEW_ID.fullmatch(value) is None:
        raise Fault(FRAMING_BAD_PARAMS, {"field": key})
    return ReviewId(value)


def optional_str(params: Mapping[str, object], key: str) -> str | None:
    """One optional string: absent and null both give None."""

    value = params.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise Fault(FRAMING_BAD_PARAMS, {"field": key})
    return value


def optional_int(params: Mapping[str, object], key: str) -> int | None:
    """One optional integer: absent and null both give None."""

    value = params.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise Fault(FRAMING_BAD_PARAMS, {"field": key})
    return value
