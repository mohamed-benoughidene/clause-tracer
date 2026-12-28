"""Drop the late answer to a bridge call whose page has gone (S12D-M2-T5).

Input:   the pywebview window object.
Output:  nothing; the window's `evaluate_js` drops one error from now on.
Effects: replaces the window's `evaluate_js` with a wrapper, and adds a filter to pywebview's log.

A dropped answer loses nothing. The shell keeps the events (`EngineClient`), and each page asks
for them from its own number, which it takes before it starts or reads a review.
"""

import logging
from collections.abc import Callable
from typing import Any, Final

ANSWER_CALLBACK_PREFIX: Final = "window.pywebview._returnValuesCallbacks["
# What WebKitGTK reports when the new page has no bridge yet. Only an answer to the page before
# can come so early: a page makes its first call when its bridge is there.
NO_BRIDGE_YET: Final = "ReferenceError: Can't find variable: pywebview "


def _is_worth_logging(record: logging.LogRecord) -> bool:
    return NO_BRIDGE_YET not in record.getMessage()


def install(window: Any) -> None:
    """Drop only the error of an answer to a callback the page no longer has.

    pywebview answers a bridge call with `window.evaluate_js`, from a thread of its own. When
    the page changed meanwhile, the callback is gone and pywebview raises. Nothing else is
    dropped: another script error, or another kind of error, still raises. The GTK window does not
    raise when the new page has no bridge yet. It writes that to the log, so the log drops it.
    """

    from webview.errors import JavascriptException

    original: Callable[[str, Any], Any] = window.evaluate_js

    def evaluate_js(script: str, callback: Any = None) -> Any:
        try:
            return original(script, callback)
        except JavascriptException:
            if not script.startswith(ANSWER_CALLBACK_PREFIX):
                raise
            return None

    window.evaluate_js = evaluate_js
    logging.getLogger("pywebview").addFilter(_is_worth_logging)
