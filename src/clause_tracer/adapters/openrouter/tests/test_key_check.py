"""The key check (S9-M5-T4): status only, no body, no key in any error or log."""

import logging

import httpx2
import pytest

from clause_tracer.adapters.openrouter import check_key
from clause_tracer.core import (
    ModelTimeoutError,
    NetworkUnavailableError,
    RateLimitedError,
    ServiceFailedError,
)

CANARY_KEY = "sk-or-v1-canary-0000000000000000"
BODY_WITH_LIMITS = (
    b'{"data":{"label":"canary label","limit":12.5,"limit_remaining":3.25,'
    b'"usage":1.5,"is_free_tier":false}}'
)


def _transport(
    status: int, body: bytes = b"{}"
) -> tuple[httpx2.MockTransport, list[httpx2.Request]]:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(status, content=body)

    return httpx2.MockTransport(handler), seen


def test_accepted_key() -> None:
    transport, seen = _transport(200, BODY_WITH_LIMITS)
    assert check_key(CANARY_KEY, transport=transport) is True
    assert len(seen) == 1
    request = seen[0]
    assert request.method == "GET"
    assert str(request.url) == "https://openrouter.ai/api/v1/key"
    assert request.headers["Authorization"] == f"Bearer {CANARY_KEY}"
    assert request.content == b""


def test_rejected_key() -> None:
    transport, _ = _transport(401)
    assert check_key(CANARY_KEY, transport=transport) is False


def test_other_status_raises_a_model_service_error() -> None:
    transport, _ = _transport(429)
    with pytest.raises(RateLimitedError):
        check_key(CANARY_KEY, transport=transport)
    for status in (500, 502, 503):
        transport, _ = _transport(status)
        with pytest.raises(ServiceFailedError):
            check_key(CANARY_KEY, transport=transport)


def test_no_connection_and_timeout() -> None:
    def refuse(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError(f"refused {CANARY_KEY}", request=request)

    def slow(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout(f"slow {CANARY_KEY}", request=request)

    with pytest.raises(NetworkUnavailableError) as no_net:
        check_key(CANARY_KEY, transport=httpx2.MockTransport(refuse))
    with pytest.raises(ModelTimeoutError) as timed_out:
        check_key(CANARY_KEY, transport=httpx2.MockTransport(slow))
    for raised in (no_net, timed_out):
        assert CANARY_KEY not in repr(raised.value.context)
        assert CANARY_KEY not in str(raised.value)
        assert raised.value.__cause__ is None
        assert raised.value.__suppress_context__


def test_body_and_key_never_reach_the_log(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    transport, _ = _transport(200, BODY_WITH_LIMITS)
    check_key(CANARY_KEY, transport=transport)
    text = caplog.text
    assert CANARY_KEY not in text
    for fragment in ("canary label", "limit_remaining", "12.5", "3.25"):
        assert fragment not in text


@pytest.mark.parametrize("key", [f"{CANARY_KEY}\u200b", f"{CANARY_KEY}\u00e9"])
def test_a_key_that_cannot_be_sent_is_rejected_and_nothing_is_sent(key: str) -> None:
    transport, seen = _transport(200)
    assert check_key(key, transport=transport) is False
    assert not seen


def test_a_body_that_cannot_be_decoded_is_a_network_error() -> None:
    def broken(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.DecodingError(f"broken {CANARY_KEY}", request=request)

    with pytest.raises(NetworkUnavailableError) as raised:
        check_key(CANARY_KEY, transport=httpx2.MockTransport(broken))
    assert CANARY_KEY not in str(raised.value)
    assert raised.value.__suppress_context__
