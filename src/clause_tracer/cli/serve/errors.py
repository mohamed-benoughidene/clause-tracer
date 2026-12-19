"""The error body of the engine protocol: one failure as one message.

Input:   an exception.
Output:  a dict with `code` and `context`, holding ids, counts and short
         codes only, never contract text, a name, a path or a passphrase.
Effects: none.
"""

from collections.abc import Mapping

from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.serve.wire import Fault
from clause_tracer.core import ClauseTracerError, ReviewId

_MAX_TEXT = 200


class ServeRefusal(Exception):
    """A refusal only the window can meet: no exit code and no CLI words."""

    def __init__(self, code: str, context: Mapping[str, str | int]) -> None:
        super().__init__(code)
        self.code = code
        self.context = dict(context)


class ReviewRunning(ServeRefusal):
    """A second run was asked while one runs."""

    def __init__(self, review_id: ReviewId) -> None:
        super().__init__("review_running", {"review_id": review_id})


def _clean(context: Mapping[str, object]) -> dict[str, object]:
    kept: dict[str, object] = {}
    for key, value in context.items():
        if isinstance(value, str):
            if len(value) <= _MAX_TEXT:
                kept[key] = value
        elif isinstance(value, (int, bool)):
            kept[key] = value
    return kept


def error_body(error: BaseException) -> dict[str, object]:
    """Map one failure to `{"code": ..., "context": {...}}`."""

    if isinstance(error, Fault):
        return {"code": error.code, "context": _clean(error.context)}
    if isinstance(error, CommandRefused):
        context = dict(error.values)
        if "id" in context:
            context["review_id"] = context.pop("id")
        return {"code": error.key, "context": _clean(context)}
    if isinstance(error, ClauseTracerError):
        return {"code": error.code, "context": _clean(error.context)}
    if isinstance(error, ServeRefusal):
        return {"code": error.code, "context": _clean(error.context)}
    return {"code": "internal", "context": {}}
