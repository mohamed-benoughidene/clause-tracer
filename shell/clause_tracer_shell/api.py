"""The facade that a page calls through the bridge.

Input:   a method and its params from a page, or a shell-only request.
Output:  plain dictionaries, never an exception and never a traceback.
Raises:  nothing to the page.
Effects: sends requests to the engine, opens file dialogs and opens a link.
"""

from collections.abc import Mapping
from typing import Final, Protocol
from urllib.parse import urlsplit

from clause_tracer_shell.allowed import BridgeRefusal, check_call
from clause_tracer_shell.client import EngineClient, EngineError
from clause_tracer_shell.wire import encode_request

EVENT_WAIT_SECONDS: Final = 25.0
MAX_EVENT_POSITION: Final = 2_000_000_000
# Only the line's length matters here. The id is longer than any real client id
# (those look like "c123456"), so a line that passes the probe also fits on the wire.
_PROBE_REQUEST_ID: Final = "c" + "9" * 12


class Dialogs(Protocol):
    """The file dialogs of the window."""

    def pick_file(self) -> str | None: ...

    def save_file(self, suggested: str) -> str | None: ...


class Opener(Protocol):
    """The system browser."""

    def open_url(self, url: str) -> None: ...


def _is_web_url(url: str) -> bool:
    """True for an http or https URL with a host and no space or control character."""
    has_bad_character = any(
        character == " " or ord(character) < 0x20 or ord(character) == 0x7F for character in url
    )
    if has_bad_character:
        return False
    parts = urlsplit(url)
    return parts.scheme in ("https", "http") and bool(parts.hostname)


class Api:
    """The public methods of the bridge: they are the only ones a page sees."""

    def __init__(
        self,
        client: EngineClient,
        dialogs: Dialogs,
        opener: Opener,
        *,
        poll_seconds: float = EVENT_WAIT_SECONDS,
    ) -> None:
        self._client = client
        self._dialogs = dialogs
        self._opener = opener
        self._poll_seconds = poll_seconds

    def call(self, method: str, params: dict[str, object]) -> dict[str, object]:
        """Run an engine request, or return the refusal as data."""
        try:
            check_call(method, params)
        except BridgeRefusal as error:
            return {"ok": False, "error": {"code": error.code, "context": dict(error.context)}}
        try:
            encode_request(_PROBE_REQUEST_ID, method, params)
        except ValueError:
            is_paste = method == "create_draft" and "text" in params
            code = "paste_too_large" if is_paste else "request_too_large"
            return {"ok": False, "error": {"code": code, "context": {}}}
        try:
            result = self._client.call(method, params)
        except EngineError as error:
            return {"ok": False, "error": {"code": error.code, "context": dict(error.context)}}
        return {"ok": True, "result": dict(result)}

    def next_events(self, after: int) -> dict[str, object]:
        """Wait for events after `after`, then return them and the last number."""
        if not isinstance(after, int) or not 0 <= after <= MAX_EVENT_POSITION:
            return {"events": [], "last": 0}
        events, last = self._client.events_after(after, self._poll_seconds)
        return {"events": [dict(event) for event in events], "last": last}

    def event_position(self) -> int:
        """The highest event number so far."""
        return self._client.position()

    def pick_file(self) -> str | None:
        """Ask the user for a file to read."""
        return self._dialogs.pick_file()

    def save_file(self, suggested: str) -> str | None:
        """Ask the user for a place to write a file."""
        return self._dialogs.save_file(suggested)

    def open_link(self, url: str) -> dict[str, object]:
        """Open an http or https link in the system browser, after the page's warning."""
        if not _is_web_url(url):
            return {"ok": False, "error": {"code": "bad_url", "context": {}}}
        self._opener.open_url(url)
        return {"ok": True}

    def app_info(self) -> dict[str, object]:
        """The app version and the protocol version, from the hello result."""
        hello: Mapping[str, object] = self._client.hello_result
        return {
            "app_version": hello.get("app_version", ""),
            "protocol_version": hello.get("protocol_version", ""),
        }
