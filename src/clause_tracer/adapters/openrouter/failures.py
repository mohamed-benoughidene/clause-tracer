"""What each failed answer of OpenRouter means (S9-M4-T5).

One table turns an HTTP status and the error object of the body into a
`ModelServiceError`, and says whether the call may be tried again. Only codes
and numbers are kept in the error: the message text of OpenRouter can echo
the request, so it is read and never copied.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from clause_tracer.core import (
    InvalidApiKeyError,
    ModelReplyInvalidError,
    ModelServiceError,
    ModelTimeoutError,
    NetworkUnavailableError,
    NoCreditError,
    NoPrivateModelError,
    RateLimitedError,
    RequestRefusedError,
)

IN_FLIGHT_BUDGET = "openrouter_in_flight_budget"
KEY_LIMIT_PHRASE = "key limit exceeded"
POLICY_BLOCKS = frozenset({"content_policy_violation", "refusal"})


@dataclass(frozen=True, slots=True)
class Failure:
    """A failed call: the error to raise, whether a new try may help, the wait and the cost."""

    error: ModelServiceError
    retry: bool
    wait_seconds: int | None = None
    cost_usd: Decimal | None = None


def failure_for_status(
    status: int,
    error: Mapping[str, object] | None,
    *,
    retry_after_seconds: int | None,
    private: bool,
    step: str,
) -> Failure:
    """The failure for one HTTP status, with the `error` object of the body, if any."""

    context: dict[str, str | int] = {"step": step, "status": status}
    metadata = _mapping(error.get("metadata")) if error is not None else {}
    if status == 401:
        return Failure(InvalidApiKeyError(context), retry=False)
    if status == 402:
        if metadata.get("limit_source") == IN_FLIGHT_BUDGET:
            return _rate_limited(context, retry_after_seconds)
        return Failure(NoCreditError(context), retry=False)
    if status == 403:
        return Failure(_for_403(context, error, metadata), retry=False)
    if status == 404 and private:
        return Failure(NoPrivateModelError(context), retry=False)
    if status == 408:
        return Failure(ModelTimeoutError(context), retry=True, wait_seconds=retry_after_seconds)
    if status == 429:
        return _rate_limited(context, retry_after_seconds)
    if status == 503 and private and retry_after_seconds is None:
        return Failure(NoPrivateModelError(context), retry=False)
    if 400 <= status < 500:
        return Failure(RequestRefusedError(context), retry=False)
    if 500 <= status < 600:
        return Failure(
            NetworkUnavailableError(context), retry=True, wait_seconds=retry_after_seconds
        )
    return Failure(ModelReplyInvalidError(context), retry=False)


def _rate_limited(context: Mapping[str, str | int], wait: int | None) -> Failure:
    return Failure(
        RateLimitedError(context, retry_after_seconds=wait), retry=True, wait_seconds=wait
    )


def _for_403(
    context: Mapping[str, str | int],
    error: Mapping[str, object] | None,
    metadata: Mapping[str, object],
) -> ModelServiceError:
    message = error.get("message") if error is not None else None
    is_key_limit = isinstance(message, str) and KEY_LIMIT_PHRASE in message.casefold()
    is_policy_block = metadata.get("error_type") in POLICY_BLOCKS or "patterns" in metadata
    if is_key_limit:
        return NoCreditError(context)
    if is_policy_block:
        return RequestRefusedError(context)
    return InvalidApiKeyError(context)


def _mapping(value: object) -> Mapping[str, object]:
    return value if isinstance(value, Mapping) else {}
