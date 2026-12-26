"""Show what a late answer does to a page that has gone (S12D-M2-T5). A test helper.

Usage: python late_answer_probe.py FOLDER RESULT [--drop-late-answers]
Input:   an empty folder for two pages, and the path of the result file.
Output:  JSON: `errors`, the errors that a thread raised, and `title`, the page at the end.
Effects: opens a real window, and writes the two pages and the result file.
"""

import json
import sys
import threading
import time
from pathlib import Path

import webview

from clause_tracer_shell import late_answers

WAIT_SECONDS = 30.0
SETTLE_SECONDS = 2.0
FIRST_PAGE = """<!DOCTYPE html><title>first</title><script>
window.addEventListener("pywebviewready", () => window.pywebview.api.next_events(0));
</script>"""
SECOND_PAGE = """<!DOCTYPE html><title>second</title><script>
window.addEventListener("pywebviewready", () => window.pywebview.api.second_is_ready());
</script>"""


class _Bridge:
    """Answers `next_events` only after the page changed, as a long poll can."""

    def __init__(self) -> None:
        self._asked = threading.Event()
        self._second = threading.Event()

    def next_events(self, after: int) -> dict[str, object]:
        self._asked.set()
        self._second.wait(WAIT_SECONDS)
        return {"events": [], "last": after}

    def second_is_ready(self) -> None:
        self._second.set()


def main() -> None:
    folder, result = Path(sys.argv[1]), Path(sys.argv[2])
    (folder / "first.html").write_text(FIRST_PAGE, encoding="utf-8")
    (folder / "second.html").write_text(SECOND_PAGE, encoding="utf-8")
    errors: list[str] = []
    threading.excepthook = lambda args: errors.append(args.exc_type.__name__)
    bridge = _Bridge()
    window = webview.create_window("probe", (folder / "first.html").as_uri(), js_api=bridge)
    assert window is not None
    if "--drop-late-answers" in sys.argv:
        late_answers.install(window)

    def drive() -> None:
        was_asked = bridge._asked.wait(WAIT_SECONDS)
        window.load_url((folder / "second.html").as_uri())
        is_second = bridge._second.wait(WAIT_SECONDS)
        time.sleep(SETTLE_SECONDS)
        title = window.evaluate_js("document.title") if was_asked and is_second else None
        result.write_text(json.dumps({"errors": errors, "title": title}), encoding="utf-8")
        window.destroy()

    webview.start(drive, http_server=False, private_mode=True, debug=False)


if __name__ == "__main__":
    main()
