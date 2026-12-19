"""The settings shape: the three new fields and their checks (S12A-M1-T1)."""

import dataclasses

import pytest

from clause_tracer.core import Settings


def _settings(**changes: object) -> Settings:
    settings = Settings(
        default_model="m",
        step_models=(),
        private_mode_default=True,
        send_why_notes=False,
        auto_delete_days=30,
        data_dir="/d",
        log_level="info",
    )
    return dataclasses.replace(settings, **changes)  # type: ignore[arg-type]


def test_new_fields_have_defaults() -> None:
    settings = _settings()
    assert settings.theme == "system"
    assert settings.text_size == 100
    assert settings.notify_when_done is True


def test_every_theme_builds() -> None:
    for theme in ("system", "light", "dark"):
        assert _settings(theme=theme).theme == theme


def test_every_text_size_builds() -> None:
    for text_size in (100, 125, 150, 200):
        assert _settings(text_size=text_size).text_size == text_size


def test_bad_theme_raises() -> None:
    with pytest.raises(ValueError, match="theme must be system, light or dark"):
        _settings(theme="blue")


def test_bad_text_size_raises() -> None:
    with pytest.raises(ValueError, match="text_size must be 100, 125, 150 or 200"):
        _settings(text_size=110)
