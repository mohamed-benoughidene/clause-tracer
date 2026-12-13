"""The OpenRouter client: one call, with its tries (S9-M4-T5).

`OpenRouterClient.complete` sends one `AiRequest` and returns the exact
`AiReply`. A call that fails for a reason a new try can fix (no connection, a
timeout, `408`, `429`, a busy `402`, `502`, other `5xx`) is tried again up to
`RETRIES` times, so one call is at most `RETRIES + 1` requests (Spec 6.2:
"retried 3 times"). The pause follows `Retry-After` when OpenRouter gives it
and is a jittered, growing wait when it does not. A wait longer than
`LONGEST_WAIT_SECONDS` is not slept: the error is raised at once with the
wait, because the runner cannot cancel a sleep.

A caller may pass `before_attempt`. It runs before each request, retries included,
and an error it raises stops the call (the spend guard of S9-M6-T2 uses it). A
caller may also pass `on_failed_cost`. It gets the cost of a try that failed
when the answer names one.

The key is asked for on every call, so a changed key applies from the next
call (ADR 0005). It is used for one header and kept nowhere else: not in a
repr, a log line, an error or an error's chain.
"""

import logging
import random
import time
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from email.utils import parsedate_to_datetime

import httpx2

from clause_tracer.adapters.openrouter.failures import Failure
from clause_tracer.adapters.openrouter.reply import read_answer
from clause_tracer.adapters.openrouter.request import build_body, encode_body
from clause_tracer.core import (
    AiReply,
    AiRequest,
    InvalidApiKeyError,
    ModelTimeoutError,
    NetworkUnavailableError,
    PrivacyMode,
)

BASE_URL = "https://openrouter.ai/api/v1"
CHAT_PATH = "/chat/completions"
RETRIES = 3
LONGEST_WAIT_SECONDS = 60
FIRST_WAIT_SECONDS = 1.0
TIMEOUT = httpx2.Timeout(connect=10.0, read=120.0, write=30.0, pool=10.0)

_LOG = logging.getLogger("clause_tracer.adapters.openrouter")


def quiet_transport_logs() -> None:
    """Keep the transport libraries from logging requests, whatever the app sets."""

    for name in ("httpx2", "httpcore2"):
        logging.getLogger(name).setLevel(logging.WARNING)


class OpenRouterClient:
    """The `AiClient` port, for OpenRouter."""

    def __init__(
        self,
        *,
        key: Callable[[], str],
        transport: httpx2.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        jitter: Callable[[], float] = random.random,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        base_url: str = BASE_URL,
        before_attempt: Callable[[], None] | None = None,
        on_failed_cost: Callable[[Decimal], None] | None = None,
    ) -> None:
        quiet_transport_logs()
        self._key = key
        self._sleep = sleep
        self._jitter = jitter
        self._now = now
        self._url = base_url + CHAT_PATH
        self._before_attempt = before_attempt
        self._on_failed_cost = on_failed_cost
        self._http = httpx2.Client(transport=transport, timeout=TIMEOUT)

    def __repr__(self) -> str:
        return "OpenRouterClient()"

    def close(self) -> None:
        """Close the connections."""

        self._http.close()

    def __enter__(self) -> "OpenRouterClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def complete(self, request: AiRequest) -> AiReply:
        """Send one call and return its exact reply, or raise a model-service error."""

        content = encode_body(build_body(request))
        private = request.privacy_mode is PrivacyMode.ON
        failure: Failure | None = None
        for attempt in range(RETRIES + 1):
            if attempt > 0:
                assert failure is not None
                self._pause(attempt, failure.wait_seconds)
            if self._before_attempt is not None:
                self._before_attempt()
            result = self._send(content, request, private=private)
            if isinstance(result, AiReply):
                _LOG.info(
                    "reply step=%s model=%s provider=%s input=%d cached=%d output=%d tries=%d",
                    request.step,
                    result.model_used,
                    result.provider_used,
                    result.usage.input_tokens,
                    result.usage.cached_input_tokens,
                    result.usage.output_tokens,
                    attempt + 1,
                )
                return result
            failure = result
            cost = failure.cost_usd
            if cost is not None and self._on_failed_cost is not None:
                self._on_failed_cost(cost)
            wait = failure.wait_seconds
            too_long = wait is not None and wait > LONGEST_WAIT_SECONDS
            if not failure.retry or too_long:
                raise failure.error
        assert failure is not None
        raise failure.error

    def _send(self, content: bytes, request: AiRequest, *, private: bool) -> AiReply | Failure:
        context = {"step": request.step}
        key = self._key()
        # A header takes printable ASCII only. The library's error for anything
        # else holds the whole header, so such a key is refused here.
        is_sendable = key.isascii() and key.isprintable()
        if not is_sendable:
            return Failure(InvalidApiKeyError(context), retry=False)
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        try:
            response = self._http.post(self._url, content=content, headers=headers)
        except httpx2.TimeoutException:
            return Failure(ModelTimeoutError(context), retry=True)
        except httpx2.RequestError:
            # A lost connection, or a body the library cannot decode.
            return Failure(NetworkUnavailableError(context), retry=True)
        return read_answer(
            response.status_code,
            response.content,
            retry_after_seconds=self._retry_after(response.headers.get("Retry-After")),
            private=private,
            step=request.step,
        )

    def _pause(self, attempt: int, wait_seconds: int | None) -> None:
        if wait_seconds is not None:
            self._sleep(float(wait_seconds))
            return
        self._sleep(FIRST_WAIT_SECONDS * 2 ** (attempt - 1) * (0.5 + self._jitter()))

    def _retry_after(self, value: str | None) -> int | None:
        """The wait in whole seconds from a `Retry-After` header: seconds or a date."""

        if value is None:
            return None
        text = value.strip()
        if text.isascii() and text.isdigit():
            return int(text)
        try:
            when = parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        return max(0, int((when - self._now()).total_seconds()))
