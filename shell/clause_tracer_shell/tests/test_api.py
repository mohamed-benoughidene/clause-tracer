"""Tests for `Api`: the one facade that a page calls through the bridge."""

from collections.abc import Mapping
from typing import cast

import pytest

from clause_tracer_shell.api import Api, Dialogs, Opener
from clause_tracer_shell.client import REQUEST_SECONDS, REWRITE_SECONDS, EngineClient, EngineError
from clause_tracer_shell.wire import MAX_LINE_BYTES, encode_request


class FakeClient:
    """A stand-in engine client that records its calls."""

    def __init__(
        self,
        result: Mapping[str, object] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.result: Mapping[str, object] = result or {}
        self.error = error
        self.calls: list[tuple[str, Mapping[str, object]]] = []
        self.timeouts: list[float] = []
        # How long the engine takes to answer; a call that times out first raises.
        self.delay = 0.0
        self.after: int | None = None
        self.timeout: float | None = None
        self.events: tuple[list[Mapping[str, object]], int] = ([], 0)
        self.at = 0
        self.hello_result: Mapping[str, object] = {
            "app_version": "1.2.3",
            "protocol_version": "1.0.0",
        }

    def call(
        self,
        method: str,
        params: Mapping[str, object],
        timeout: float = 120.0,
    ) -> Mapping[str, object]:
        self.calls.append((method, params))
        self.timeouts.append(timeout)
        if self.delay > timeout:
            raise EngineError("timeout", {})
        if self.error is not None:
            raise self.error
        return self.result

    def events_after(self, after: int, timeout: float) -> tuple[list[Mapping[str, object]], int]:
        self.after = after
        self.timeout = timeout
        return self.events

    def position(self) -> int:
        return self.at


class FakeDialogs:
    """A stand-in for the file dialogs."""

    def __init__(self) -> None:
        self.picked = "a/contract.pdf"
        self.saved: list[str] = []

    def pick_file(self) -> str | None:
        return self.picked

    def save_file(self, suggested: str) -> str | None:
        self.saved.append(suggested)
        return "a/report.pdf"


class FakeOpener:
    """A stand-in for the system browser."""

    def __init__(self) -> None:
        self.urls: list[str] = []

    def open_url(self, url: str) -> None:
        self.urls.append(url)


def _api(
    client: FakeClient,
    dialogs: FakeDialogs | None = None,
    opener: FakeOpener | None = None,
    poll_seconds: float = 25.0,
    short_seconds: float = REQUEST_SECONDS,
    long_seconds: float = REWRITE_SECONDS,
) -> Api:
    return Api(
        cast(EngineClient, client),
        cast(Dialogs, dialogs or FakeDialogs()),
        cast(Opener, opener or FakeOpener()),
        poll_seconds=poll_seconds,
        short_seconds=short_seconds,
        long_seconds=long_seconds,
    )


def test_a_rewrite_waits_the_long_limit_and_the_other_requests_the_short_one() -> None:
    client = FakeClient(result={})
    api = _api(client)
    api.call("rewrite_clause", {"review_id": "r", "clause_id": "5.5"})
    api.call("rewrite_message", {"review_id": "r"})
    api.call("edit_suggestion", {"review_id": "r", "clause_id": "5.5", "text": "x"})
    api.call("start_review", {"review_id": "r"})
    api.call("get_review", {"review_id": "r"})
    assert client.timeouts == [REWRITE_SECONDS, REWRITE_SECONDS, REWRITE_SECONDS, 120.0, 120.0]


def test_a_slow_rewrite_answer_arrives_after_the_short_limit() -> None:
    # The limits are passed in, so the test takes under a second: 0.2 s answers beat 0.1 s
    # for a rewrite (long limit 0.5 s), and lose for any other request (short limit 0.1 s).
    client = FakeClient(result={"result": "rewritten"})
    client.delay = 0.2
    api = _api(client, short_seconds=0.1, long_seconds=0.5)
    assert api.call("rewrite_clause", {"review_id": "r", "clause_id": "5.5"}) == {
        "ok": True,
        "result": {"result": "rewritten"},
    }
    assert api.call("get_review", {"review_id": "r"})["ok"] is False


def test_call_forwards_and_wraps() -> None:
    client = FakeClient(result={"a": 1})
    api = _api(client)

    assert api.call("list_reviews", {}) == {"ok": True, "result": {"a": 1}}
    assert client.calls == [("list_reviews", {})]


def test_call_refuses_unknown_method() -> None:
    client = FakeClient()
    api = _api(client)

    answer = api.call("format_the_disk", {})

    assert answer == {
        "ok": False,
        "error": {"code": "unknown_method", "context": {"method": "format_the_disk"}},
    }
    assert client.calls == []


def test_engine_error_is_wrapped() -> None:
    client = FakeClient(error=EngineError("review_running", {"review_id": "r1"}))
    api = _api(client)

    answer = api.call("start_review", {"review_id": "r1"})

    assert answer == {
        "ok": False,
        "error": {"code": "review_running", "context": {"review_id": "r1"}},
    }


def test_engine_gone_is_wrapped() -> None:
    client = FakeClient(error=EngineError("engine_gone", {}))
    api = _api(client)

    answer = api.call("list_reviews", {})

    assert answer == {"ok": False, "error": {"code": "engine_gone", "context": {}}}


def test_paste_too_large_is_refused_by_the_facade() -> None:
    client = FakeClient()
    api = _api(client)

    answer = api.call("create_draft", {"review_id": "r1", "text": "a" * 1_100_000})

    assert answer == {"ok": False, "error": {"code": "paste_too_large", "context": {}}}
    assert client.calls == []


def test_paste_that_fits_only_with_a_short_id_is_refused() -> None:
    # A real id is longer than "c1", so a paste that is 5 bytes under the limit
    # with "c1" can still be too large on the wire.
    text_length = (
        MAX_LINE_BYTES
        - len(encode_request("c1", "create_draft", {"review_id": "x", "text": ""}))
        - 5
    )
    client = FakeClient()

    answer = _api(client).call("create_draft", {"review_id": "x", "text": "a" * text_length})

    assert answer == {"ok": False, "error": {"code": "paste_too_large", "context": {}}}
    assert client.calls == []


def test_paste_with_non_ascii_counts_wire_bytes() -> None:
    refused_client = FakeClient()
    refused = _api(refused_client).call("create_draft", {"review_id": "r1", "text": "é" * 180_000})
    sent_client = FakeClient(result={"review_id": "r1"})
    sent = _api(sent_client).call("create_draft", {"review_id": "r1", "text": "é" * 100_000})

    assert refused == {"ok": False, "error": {"code": "paste_too_large", "context": {}}}
    assert refused_client.calls == []
    assert sent == {"ok": True, "result": {"review_id": "r1"}}
    assert len(sent_client.calls) == 1


def test_next_events_returns_events_and_last() -> None:
    client = FakeClient()
    client.events = ([{"seq": 1, "event": "progress"}], 1)
    api = _api(client)

    assert api.next_events(0) == {"events": [{"seq": 1, "event": "progress"}], "last": 1}
    assert client.after == 0
    assert client.timeout == 25.0


def test_next_events_uses_poll_seconds() -> None:
    client = FakeClient()

    _api(client, poll_seconds=0.5).next_events(0)

    assert client.timeout == 0.5


@pytest.mark.parametrize("after", [-1, "3"])
def test_next_events_refuses_a_bad_position(after: object) -> None:
    client = FakeClient()
    api = _api(client)

    assert api.next_events(cast(int, after)) == {"events": [], "last": 0}
    assert client.after is None


def test_event_position() -> None:
    client = FakeClient()
    client.at = 7

    assert _api(client).event_position() == 7


def test_open_link_accepts_https() -> None:
    opener = FakeOpener()

    assert _api(FakeClient(), opener=opener).open_link("https://example.com/page") == {"ok": True}
    assert opener.urls == ["https://example.com/page"]


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "javascript:alert(1)",
        "ftp://example.com",
        "https://",
        "https://example.com/a b",
    ],
)
def test_open_link_refuses(url: str) -> None:
    opener = FakeOpener()

    answer = _api(FakeClient(), opener=opener).open_link(url)

    assert answer == {"ok": False, "error": {"code": "bad_url", "context": {}}}
    assert opener.urls == []


def test_dialogs_are_forwarded() -> None:
    dialogs = FakeDialogs()
    api = _api(FakeClient(), dialogs=dialogs)

    assert api.pick_file() == "a/contract.pdf"
    assert api.save_file("report.pdf") == "a/report.pdf"
    assert dialogs.saved == ["report.pdf"]


def test_app_info_comes_from_hello() -> None:
    answer = _api(FakeClient()).app_info()

    assert answer == {"app_version": "1.2.3", "protocol_version": "1.0.0"}


def test_public_methods_are_exactly_these() -> None:
    names = {name for name in dir(Api) if not name.startswith("_")}

    assert names == {
        "call",
        "start_state",
        "next_events",
        "event_position",
        "pick_file",
        "save_file",
        "open_link",
        "app_info",
        "list_tabs",
        "open_tab",
        "close_tab",
        "answer_ask",
        "keep_form",
        "take_form",
    }


def test_a_kept_form_is_given_once() -> None:
    api = _api(FakeClient())
    assert api.take_form() == {"form": None}

    assert api.keep_form({"text": "old"}) == {"ok": True}
    assert api.keep_form({"text": "new"}) == {"ok": True}

    assert api.take_form() == {"form": {"text": "new"}}
    assert api.take_form() == {"form": None}


def test_a_form_that_is_not_a_dictionary_is_refused() -> None:
    api = _api(FakeClient())
    api.keep_form({"text": "typed"})

    answer = api.keep_form(cast(dict[str, object], "typed"))

    assert answer == {"ok": False, "error": {"code": "bad_params", "context": {"field": "form"}}}
    assert api.take_form() == {"form": {"text": "typed"}}


def test_answer_ask_returns_the_result() -> None:
    api = _api(FakeClient())
    pending = api._open_ask("a1")

    answer = api.answer_ask("a1", {"passphrase": "x"})

    assert answer == {"ok": True}
    assert pending.done.wait(1)
    assert pending.result == {"passphrase": "x"}


def test_answer_ask_for_an_unknown_id_is_refused() -> None:
    answer = _api(FakeClient()).answer_ask("no-such-ask", {})

    assert answer == {"ok": False, "error": {"code": "bad_params", "context": {"field": "ask_id"}}}


REVIEW_A = "a" * 32
REVIEW_B = "b" * 32


def test_open_tab_adds_and_updates() -> None:
    api = _api(FakeClient())

    api.open_tab(REVIEW_A, "First contract", "review.html")
    api.open_tab(REVIEW_B, "Second contract", "running.html")
    answer = api.open_tab(REVIEW_A, "Renamed", "output.html")

    assert answer == {
        "tabs": [
            {"id": REVIEW_A, "title": "Renamed", "page": "output.html"},
            {"id": REVIEW_B, "title": "Second contract", "page": "running.html"},
        ]
    }
    assert api.list_tabs() == answer


@pytest.mark.parametrize(
    ("review_id", "page"),
    [
        ("A" * 32, "review.html"),
        ("a" * 31, "review.html"),
        ("g" * 32, "review.html"),
        (REVIEW_A, "home.html"),
        (REVIEW_A, "../review.html"),
    ],
)
def test_open_tab_refuses_bad_id_and_page(review_id: str, page: str) -> None:
    api = _api(FakeClient())

    answer = api.open_tab(review_id, "Title", page)

    assert answer == {"tabs": []}


def test_open_tab_cuts_the_title_at_120_characters() -> None:
    api = _api(FakeClient())

    answer = api.open_tab(REVIEW_A, "x" * 200, "review.html")

    tabs = cast(list[dict[str, str]], answer["tabs"])
    assert tabs[0]["title"] == "x" * 120


def test_close_tab_removes() -> None:
    api = _api(FakeClient())
    api.open_tab(REVIEW_A, "First", "review.html")
    api.open_tab(REVIEW_B, "Second", "review.html")

    answer = api.close_tab(REVIEW_A)

    assert answer == {"tabs": [{"id": REVIEW_B, "title": "Second", "page": "review.html"}]}
