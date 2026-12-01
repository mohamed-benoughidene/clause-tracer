"""The Hypothesis profiles of the repo (S3-M5-T15, S5-M6-T5)."""

import pytest
from conftest import load_hypothesis_profile
from hypothesis import settings


def test_deadline_is_off() -> None:
    assert settings().deadline is None


def test_nightly_profile_is_registered() -> None:
    assert settings.get_profile("nightly").max_examples == 2000
    assert settings.get_profile("nightly").derandomize is False
    assert settings.get_profile("nightly").deadline is None
    assert settings.get_profile("nightly").database is None


def test_profile_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    before = settings().max_examples
    try:
        monkeypatch.setenv("HYPOTHESIS_PROFILE", "nightly")
        load_hypothesis_profile()
        assert settings().max_examples == 2000
    finally:
        monkeypatch.undo()
        load_hypothesis_profile()
    assert settings().max_examples == before
