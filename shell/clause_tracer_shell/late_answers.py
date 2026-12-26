"""Drop the late answer to a bridge call whose page has gone (S12D-M2-T5).

Input:   the pywebview window object.
Output:  nothing; the window's `evaluate_js` drops one error from now on.
Effects: replaces the window's `evaluate_js` with a wrapper.
"""

from collections.abc import Callable
from typing import Any, Final

ANSWER_CALLBACK_PREFIX: Final = "window.pywebview._returnValuesCallbacks["


def install(window: Any) -> None:
    """Drop only the error of an answer to a callback the page no longer has.

    pywebview answers a bridge call with `window.evaluate_js`, from a thread of its own. When
    the page changed meanwhile, the callback is gone and pywebview raises. Nothing else is
    dropped: another script error, or another kind of error, still raises.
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
