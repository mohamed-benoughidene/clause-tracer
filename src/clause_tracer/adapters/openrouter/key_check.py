"""The key check: one GET to OpenRouter's key page (S9-M5-T4).

The check reads the HTTP status and nothing else. 200 means OpenRouter
accepts the key, 401 means it does not. The body holds the key's limit and
usage; the app shows no account credit (Spec 9), so the body is never read,
kept or logged. The key is used for one header and kept nowhere else.
"""

import httpx2

from clause_tracer.adapters.openrouter.client import BASE_URL, TIMEOUT, quiet_transport_logs
from clause_tracer.adapters.openrouter.failures import failure_for_status
from clause_tracer.core import ModelTimeoutError, NetworkUnavailableError

KEY_PATH = "/key"


def check_key(
    key: str,
    *,
    transport: httpx2.BaseTransport | None = None,
    base_url: str = BASE_URL,
) -> bool:
    """True when OpenRouter accepts the key, False when it answers 401.

    A key that is not printable ASCII is False, and nothing is sent: the
    library's error for it holds the whole header.

    Raises NetworkUnavailableError when there is no connection, ModelTimeoutError
    on a timeout, and the error of `failure_for_status` for any other status.
    """

    quiet_transport_logs()
    is_sendable = key.isascii() and key.isprintable()
    if not is_sendable:
        return False
    headers = {"Authorization": f"Bearer {key}"}
    try:
        with httpx2.Client(transport=transport, timeout=TIMEOUT) as http:
            response = http.get(base_url + KEY_PATH, headers=headers)
    except httpx2.TimeoutException:
        raise ModelTimeoutError({"step": "key_check"}) from None
    except httpx2.RequestError:
        raise NetworkUnavailableError({"step": "key_check"}) from None
    if response.status_code == 200:
        return True
    if response.status_code == 401:
        return False
    failure = failure_for_status(
        response.status_code,
        None,
        retry_after_seconds=None,
        private=False,
        step="key_check",
    )
    raise failure.error
