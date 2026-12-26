"""The self test that the real-window test drives through the same bridge as the page.

Input:   the bridge facade, and the environment: CT_SHELL_SELFTEST_OUT (the result
         file) and CT_SHELL_SELFTEST_CONTRACT (the contract to read).
Output:  `{"ok": true, "counts": {...}}` in the result file, or `{"ok": false, "error": ...}`.
Raises:  nothing: a failed step is written to the result file.
Effects: opens the practice review, runs a whole review on saved replies, makes two
         reports beside the result file and writes that file.
"""

import contextlib
import json
import os
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Final

from clause_tracer_shell.api import Api

# An invented passphrase for the test: the engine on a machine with no key store asks for one.
TEST_PASSPHRASE: Final = "window-test-passphrase"
REVIEW_WAIT_SECONDS: Final = 60.0


def enabled(saved_replies: Path | None) -> bool:
    """True only when the test asks for it and the engine runs on saved replies."""
    return saved_replies is not None and os.environ.get("CT_SHELL_SELFTEST") == "1"


def _call(api: Api, method: str, params: dict[str, object]) -> Mapping[str, object]:
    answer = api.call(method, params)
    if not answer.get("ok"):
        raise RuntimeError(f"{method}: {answer.get('error')}")
    result = answer.get("result")
    return result if isinstance(result, Mapping) else {}


def answer_for(event: Mapping[str, object]) -> Mapping[str, object] | None:
    """The answer of the test to an ask event, or None for any other event."""
    name = event.get("event")
    if name == "ask_passphrase":
        return {"passphrase": TEST_PASSPHRASE}
    if name == "ask_new_passphrase":
        return {"first": TEST_PASSPHRASE, "second": TEST_PASSPHRASE}
    if name == "ask_yes_no":
        return {"yes": True}
    return None


def answer_asks(api: Api, stop: threading.Event) -> None:
    """Answer each ask of the engine, as the person at the dialog would."""
    after = 0
    while not stop.is_set():
        answer = api.next_events(after)
        last = answer.get("last")
        after = last if isinstance(last, int) else after
        events = answer.get("events")
        for event in events if isinstance(events, list) else []:
            reply = answer_for(event) if isinstance(event, Mapping) else None
            if reply is not None and isinstance(event, Mapping):
                api.answer_ask(str(event.get("ask_id", "")), dict(reply))


def _wait_for_the_end(api: Api, after: int) -> None:
    """Follow the events of the review until it is ready, and fail when it is not."""
    deadline = time.monotonic() + REVIEW_WAIT_SECONDS
    while time.monotonic() < deadline:
        answer = api.next_events(after)
        last = answer.get("last")
        after = last if isinstance(last, int) else after
        events = answer.get("events")
        for event in events if isinstance(events, list) else []:
            name = event.get("event") if isinstance(event, Mapping) else None
            if name == "review_ready":
                return
            if name in ("review_failed", "review_interrupted", "engine_gone"):
                raise RuntimeError(f"the review ended with {name}")
    raise RuntimeError("the review did not end in time")


def _open_practice(api: Api) -> None:
    """Open the practice review: its ready-made results must be in the package."""
    practice_id = _call(api, "open_practice_review", {}).get("review_id")
    view = _call(api, "get_review_view", {"review_id": practice_id}).get("view")
    if not isinstance(view, Mapping) or view.get("banner") != "practice":
        raise RuntimeError("the practice review does not open")


def _journey(api: Api) -> dict[str, object]:
    """Open the practice review, run a whole review and make both reports; give the label counts."""
    _open_practice(api)
    contract = os.environ.get("CT_SHELL_SELFTEST_CONTRACT")
    if contract is None:
        raise RuntimeError("CT_SHELL_SELFTEST_CONTRACT is not set")
    review_id = uuid.uuid4().hex
    _call(api, "create_draft", {"review_id": review_id, "path": contract})
    # The saved replies were recorded for this one party, so no other name would match them.
    parties = [{"name": "Zebulon Quillfeather", "address": None, "yours": True}]
    _call(api, "update_draft", {"review_id": review_id, "parties": parties, "confirm": True})
    position = api.event_position()
    _call(api, "start_review", {"review_id": review_id})
    _wait_for_the_end(api, position)
    view = _call(api, "get_review_view", {"review_id": review_id}).get("view")
    counts = view.get("counts") if isinstance(view, Mapping) else None
    if not isinstance(counts, Mapping):
        raise RuntimeError("the review has no label counts")
    folder = Path(os.environ["CT_SHELL_SELFTEST_OUT"]).parent
    for form in ("summary", "full"):
        report = folder / f"selftest-{form}.pdf"
        params: dict[str, object] = {"review_id": review_id, "output": str(report), "format": form}
        _call(api, "build_report", params)
        if not report.read_bytes().startswith(b"%PDF"):
            raise RuntimeError(f"the {form} report is not a PDF file")
    return dict(counts)


def write_failure(error: str, close: Callable[[], None] | None = None) -> None:
    """Write a failed result when the self test cannot start, and close the window."""
    out = Path(os.environ["CT_SHELL_SELFTEST_OUT"])
    out.write_bytes(json.dumps({"ok": False, "error": error}).encode("utf-8"))
    if close is not None:
        # The window may never have started; the result file is what the test reads.
        with contextlib.suppress(Exception):
            close()


def record_thread_errors() -> list[str]:
    """Keep every error that a thread raises, so the result can name a late answer that failed.

    The window answers each bridge call from a thread of its own. When the page changed
    while the answer was on its way, that thread raised, and nothing else showed it.
    """
    errors: list[str] = []
    report = threading.excepthook

    def record(args: threading.ExceptHookArgs) -> None:
        errors.append(f"{args.exc_type.__name__}: {args.exc_value}")
        report(args)

    threading.excepthook = record
    return errors


def run(
    api: Api,
    *,
    url: Callable[[], str] | None = None,
    close: Callable[[], None] | None = None,
    thread_errors: list[str] | None = None,
) -> None:
    """Run the journey, write the result, and close the window."""
    out = Path(os.environ["CT_SHELL_SELFTEST_OUT"])
    try:
        counts = _journey(api)
        result: dict[str, object] = {"ok": True, "counts": counts}
        if url is not None:
            result["url"] = url()
    except Exception as error:
        result = {"ok": False, "error": str(error)}
    finally:
        if thread_errors is not None:
            result["thread_errors"] = list(thread_errors)
        out.write_bytes(json.dumps(result).encode("utf-8"))
        if close is not None:
            close()
