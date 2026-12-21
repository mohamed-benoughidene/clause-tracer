"""A stand-in window for the shell tests: it records calls and answers from fields."""

from collections.abc import Callable
from typing import Literal


class FakeWindow:
    """A window port with no screen behind it."""

    def __init__(self, ready: bool = True) -> None:
        self.ready = ready
        self.loaded: list[str] = []
        self.dialog_kinds: list[tuple[str, str]] = []
        self.dialog_answer: str | None = None
        self.timeout: float | None = None
        self.closing: Callable[[], bool] | None = None
        self.destroyed = False

    def load(self, url: str) -> None:
        self.loaded.append(url)

    def file_dialog(self, kind: Literal["open", "save"], suggested: str) -> str | None:
        self.dialog_kinds.append((kind, suggested))
        return self.dialog_answer

    def show_when_ready(self, timeout: float) -> bool:
        self.timeout = timeout
        return self.ready

    def destroy(self) -> None:
        self.destroyed = True

    def on_closing(self, handler: Callable[[], bool]) -> None:
        self.closing = handler

    def close(self) -> bool:
        """Act as the user closing the window."""
        return self.closing() if self.closing is not None else True
