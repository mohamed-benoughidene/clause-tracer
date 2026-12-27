"""Read the text selection of the privacy page in the real window (S12D-M4-T6). A test helper.

Usage: python selection_probe.py RESULT
Input:   the path of the result file.
Output:  JSON: `page`, the path of the page, `user_select`, the computed `user-select` of the
         body, and `selected`, the word that a selection over the first word of the text returns.
Effects: opens a real window on the shell's own pages, and writes the result file.
"""

import json
import sys
import time
from pathlib import Path

from clause_tracer_shell import guard
from clause_tracer_shell.window import PywebviewWindow

WAIT_SECONDS = 30.0
PAGES_ROOT = Path(__file__).resolve().parents[1] / "pages"
PRIVACY_PAGE = "privacy-check.html"
# Selects the first word of the first paragraph-like text, as a drag over it would.
SELECT_A_WORD = """(() => {
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node = walker.nextNode();
  while (node && node.textContent.trim().length < 3) node = walker.nextNode();
  if (!node) return null;
  const word = node.textContent.trim().split(/\\s+/)[0];
  const start = node.textContent.indexOf(word);
  const range = document.createRange();
  range.setStart(node, start);
  range.setEnd(node, start + word.length);
  const selection = window.getSelection();
  selection.removeAllRanges();
  selection.addRange(range);
  return selection.toString();
})()"""


class _Bridge:
    """The page calls the engine; this probe has no engine, so every call is refused."""

    def __getattr__(self, name: str) -> object:
        def refuse(*_args: object) -> dict[str, object]:
            return {"ok": False, "error": "no engine in the probe"}

        return refuse


def main() -> None:
    result = Path(sys.argv[1])
    port = PywebviewWindow(_Bridge(), PAGES_ROOT)
    found: dict[str, object] = {}

    def drive() -> None:
        # The window starts on the boot page; when it is shown, open the privacy page.
        port.show_when_ready(WAIT_SECONDS)
        privacy = (PAGES_ROOT / PRIVACY_PAGE).as_uri()
        assert guard.is_own_page(privacy, PAGES_ROOT), privacy
        port.load(privacy)
        time.sleep(3.0)
        # WebKit may expose only the prefixed property, so either one counts.
        found["page"] = port._window.evaluate_js("location.pathname")
        found["user_select"] = port._window.evaluate_js(
            "(() => { const s = getComputedStyle(document.body);"
            " return s.userSelect || s.webkitUserSelect || ''; })()"
        )
        found["selected"] = port._window.evaluate_js(SELECT_A_WORD)
        result.write_text(json.dumps(found), encoding="utf-8")
        port.destroy()

    import webview

    webview.start(drive, http_server=False, private_mode=True, debug=False)


if __name__ == "__main__":
    main()
