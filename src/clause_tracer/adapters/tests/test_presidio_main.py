"""Tests for the run-alone command (stage 7, S7-M3-T4)."""

from pathlib import Path

import pytest

import clause_tracer.adapters.presidio
from clause_tracer.adapters.presidio import IDENTITY, PresidioDetector
from clause_tracer.adapters.presidio import __main__ as presidio_main
from clause_tracer.core import DetectorError

SAMPLE_PATH = Path(clause_tracer.adapters.presidio.__file__).parent.joinpath(
    "samples", "sample.txt"
)


def test_main_prints_the_identity(capsys: pytest.CaptureFixture[str]) -> None:
    assert presidio_main.main() == 0
    assert capsys.readouterr().out.splitlines() == [
        "engine: spacy",
        "model: en_core_web_md 3.8.0",
        "recognisers: SpacyRecognizer",
        "window: 20000 characters, overlap 1000",
        f"identity: {IDENTITY}",
    ]


def test_main_reports_a_missing_model(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail() -> None:
        raise DetectorError({"reason": "model_missing"})

    monkeypatch.setattr(presidio_main, "check_model", fail)
    assert presidio_main.main() == 1
    assert capsys.readouterr().out.strip() == "detector_failed: model_missing"


def test_sample_detector_error_prints_detector_failed_and_returns_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(self: PresidioDetector, text: str) -> None:
        raise DetectorError({"reason": "engine_failed"})

    monkeypatch.setattr(presidio_main, "check_model", lambda: None)
    monkeypatch.setattr(PresidioDetector, "find", fail)
    assert presidio_main.main(["--sample"]) == 1
    output = capsys.readouterr().out
    assert output.splitlines()[-1] == "detector_failed: engine_failed"
    assert "Traceback" not in output


def test_main_refuses_an_unknown_argument(capsys: pytest.CaptureFixture[str]) -> None:
    assert presidio_main.main(["--other"]) == 2
    assert (
        capsys.readouterr().out.strip()
        == "usage: python -m clause_tracer.adapters.presidio [--sample]"
    )


@pytest.mark.real_model
def test_sample_run_prints_counts_and_no_words(capsys: pytest.CaptureFixture[str]) -> None:
    assert presidio_main.main(["--sample"]) == 0
    output = capsys.readouterr().out
    lines = output.splitlines()
    assert lines[4].startswith("identity: ")
    assert lines[5].startswith("suggestions: ")
    assert "Karim" not in output
    assert "Brightline" not in output
    assert "Leeds" not in output


def test_sample_file_has_six_lines() -> None:
    text = SAMPLE_PATH.read_text(encoding="utf-8")
    assert text.endswith("\n")
    assert len(text.splitlines()) == 6
