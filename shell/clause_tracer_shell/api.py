"""The facade that a page calls through the bridge.

Input:   a method and its params from a page, or a shell-only request.
Output:  plain dictionaries, never an exception and never a traceback.
Raises:  nothing to the page.
Effects: sends requests to the engine, opens file dialogs and opens a link.
"""

import re
import threading
from collections.abc import Mapping
from typing import Final, Protocol
from urllib.parse import urlsplit

from clause_tracer_shell.allowed import BridgeRefusal, check_call
from clause_tracer_shell.client import REQUEST_SECONDS, REWRITE_SECONDS, EngineClient, EngineError
from clause_tracer_shell.wire import encode_request

EVENT_WAIT_SECONDS: Final = 25.0
MAX_EVENT_POSITION: Final = 2_000_000_000
# Only the line's length matters here. The id is longer than any real client id
# (those look like "c123456"), so a line that passes the probe also fits on the wire.
_PROBE_REQUEST_ID: Final = "c" + "9" * 12
TAB_TITLE_MAX: Final = 120
TAB_PAGES: Final = frozenset(
    {"contract-check.html", "privacy-check.html", "running.html", "review.html", "output.html"}
)
_REVIEW_ID_PATTERN: Final = re.compile(r"[0-9a-f]{32}")


class Dialogs(Protocol):
    """The file dialogs of the window."""

    def pick_file(self) -> str | None: ...

    def save_file(self, suggested: str) -> str | None: ...


class Opener(Protocol):
    """The system browser."""

    def open_url(self, url: str) -> None: ...


class _PendingAsk:
    """One ask that waits for the page's answer."""

    def __init__(self) -> None:
        self.done = threading.Event()
        self.result: dict[str, object] | None = None


def _is_web_url(url: str) -> bool:
    """True for an http or https URL with a host and no space or control character."""
    has_bad_character = any(
        character == " " or ord(character) < 0x20 or ord(character) == 0x7F for character in url
    )
    if has_bad_character:
        return False
    parts = urlsplit(url)
    return parts.scheme in ("https", "http") and bool(parts.hostname)


# The requests that call the AI service for a rewrite, and wait the long limit.
LONG_METHODS: Final = frozenset(
    {"rewrite_clause", "edit_suggestion", "rewrite_message", "write_new_clause", "edit_new_clause"}
)


class Api:
    """The public methods of the bridge: they are the only ones a page sees."""

    def __init__(
        self,
        client: EngineClient,
        dialogs: Dialogs,
        opener: Opener,
        *,
        poll_seconds: float = EVENT_WAIT_SECONDS,
        short_seconds: float = REQUEST_SECONDS,
        long_seconds: float = REWRITE_SECONDS,
    ) -> None:
        self._client = client
        self._dialogs = dialogs
        self._opener = opener
        self._poll_seconds = poll_seconds
        self._short_seconds = short_seconds
        self._long_seconds = long_seconds
        # The open review tabs, in opening order. The list lives only in this object.
        self._tabs: dict[str, tuple[str, str]] = {}
        # What the user typed on a page that opened another page. Only in memory, never on disk.
        self._form: dict[str, object] | None = None
        # The asks that wait for the page's answer, by ask id.
        self._asks: dict[str, _PendingAsk] = {}
        # How the start of the engine went, for the first page.
        self._start: dict[str, str] = {"state": "starting", "code": "", "reason": ""}

    def start_state(self) -> dict[str, object]:
        """How the start went: `starting`, `ready` or `failed`, with the code and its reason."""
        return dict(self._start)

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
            timeout = self._long_seconds if method in LONG_METHODS else self._short_seconds
            result = self._client.call(method, params, timeout=timeout)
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

    def list_tabs(self) -> dict[str, object]:
        """The open review tabs, in opening order."""
        return self._tab_list()

    def open_tab(self, review_id: str, title: str, page: str) -> dict[str, object]:
        """Add a tab for an open review, or update its title and page; bad values change nothing."""
        is_id = isinstance(review_id, str) and _REVIEW_ID_PATTERN.fullmatch(review_id) is not None
        is_page = isinstance(page, str) and page in TAB_PAGES
        if is_id and is_page and isinstance(title, str):
            self._tabs[review_id] = (title[:TAB_TITLE_MAX], page)
        return self._tab_list()

    def close_tab(self, review_id: str) -> dict[str, object]:
        """Remove the tab of a review, if it has one."""
        self._tabs.pop(review_id, None)
        return self._tab_list()

    def _tab_list(self) -> dict[str, object]:
        tabs = [
            {"id": review_id, "title": title, "page": page}
            for review_id, (title, page) in self._tabs.items()
        ]
        return {"tabs": tabs}

    def keep_form(self, form: dict[str, object]) -> dict[str, object]:
        """Keep what the user typed on a page, until a page takes it. The last one wins."""
        if not isinstance(form, dict):
            return {"ok": False, "error": {"code": "bad_params", "context": {"field": "form"}}}
        self._form = dict(form)
        return {"ok": True}

    def take_form(self) -> dict[str, object]:
        """Give the kept form once, or `None`, and forget it."""
        form, self._form = self._form, None
        return {"form": form}

    def app_info(self) -> dict[str, object]:
        """The app version and the protocol version, from the hello result."""
        hello: Mapping[str, object] = self._client.hello_result
        return {
            "app_version": hello.get("app_version", ""),
            "protocol_version": hello.get("protocol_version", ""),
        }

    def answer_ask(self, ask_id: str, result: dict[str, object]) -> dict[str, object]:
        """Give the answer of the page to the ask that waits for it."""
        pending = self._asks.get(ask_id) if isinstance(ask_id, str) else None
        if pending is None:
            return {"ok": False, "error": {"code": "bad_params", "context": {"field": "ask_id"}}}
        if not isinstance(result, dict):
            return {"ok": False, "error": {"code": "bad_params", "context": {"field": "result"}}}
        pending.result = dict(result)
        pending.done.set()
        return {"ok": True}

    def _start_ready(self) -> None:
        self._start = {"state": "ready", "code": "", "reason": ""}

    def _start_failed(self, error: EngineError) -> None:
        code = error.code if isinstance(error.code, str) else "internal"
        reason = error.context.get("reason", "")
        self._start = {
            "state": "failed",
            "code": code,
            "reason": reason if isinstance(reason, str) else "",
        }

    def _open_ask(self, ask_id: str) -> _PendingAsk:
        pending = _PendingAsk()
        self._asks[ask_id] = pending
        return pending

    def _close_ask(self, ask_id: str) -> None:
        self._asks.pop(ask_id, None)
