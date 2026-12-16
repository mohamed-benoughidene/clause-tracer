"""One rule says a reply was cut off (S10-M6-T1).

The stop reason is read from the saved raw body, which every record already
holds, so no shape changes and old records work too. It sits in this adapter
and not in `core`, because `core` must not depend on the wire format of one
provider (Constitution B3, D8).
"""

import json
from collections.abc import Mapping

from clause_tracer.core import AiReply


def reply_is_cut_off(reply: AiReply) -> bool:
    """True only when the first choice stopped at the token limit.

    Input:   one reply, with its exact raw body.
    Output:  True when `choices[0]["finish_reason"]` is `"length"`.
             A body that is not JSON, has no choices or names another value
             gives False.
    Raises:  nothing.
    Effects: none.
    """

    body = _read_json(reply.raw_body)
    choices = body.get("choices") if isinstance(body, Mapping) else None
    first = choices[0] if isinstance(choices, list) and choices else None
    return isinstance(first, Mapping) and first.get("finish_reason") == "length"


def _read_json(raw: bytes) -> object:
    try:
        return json.loads(raw)
    except (ValueError, RecursionError):
        # Not JSON, or not UTF-8 (both ValueError), or nested too deep.
        return None
