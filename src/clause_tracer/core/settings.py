"""The settings shape (system design 3.4, Spec 14.3).

Loaded once at start-up, validated there, and passed in (I13).
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Settings:
    """The app's settings, loaded once at start-up (I13, Spec 14.3)."""

    default_model: str
    step_models: tuple[tuple[str, str], ...]
    private_mode_default: bool
    send_why_notes: bool
    auto_delete_days: int
    data_dir: str
    log_level: str
    theme: str = "system"
    text_size: int = 100
    notify_when_done: bool = True
    # The user left the first-launch page once, so the app opens Home from then on (Spec 3).
    welcome_done: bool = False

    def __post_init__(self) -> None:
        if self.theme not in ("system", "light", "dark"):
            raise ValueError("theme must be system, light or dark")
        if self.text_size not in (100, 125, 150, 200):
            raise ValueError("text_size must be 100, 125, 150 or 200")
