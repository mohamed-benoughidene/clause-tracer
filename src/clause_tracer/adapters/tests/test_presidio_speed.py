"""The speed of the detector on a 60,000-character text (S7-M5-T7)."""

import ast
import time
from pathlib import Path

import pytest

import clause_tracer.adapters.presidio
from clause_tracer.adapters.presidio import PresidioDetector
from clause_tracer.adapters.presidio.windows import plan_windows

SAMPLE = Path(clause_tracer.adapters.presidio.__file__).parent.joinpath("samples", "sample.txt")


def speed_text() -> str:
    """The sample text repeated until it holds 60,000 characters, then cut."""

    sample = SAMPLE.read_text(encoding="utf-8")
    repeats = 60_000 // len(sample) + 1
    return (sample * repeats)[:60_000]


def test_speed_text_is_exactly_60000_characters() -> None:
    text = speed_text()

    assert len(text) == 60_000
    assert text.startswith(SAMPLE.read_text(encoding="utf-8").splitlines()[0])


def test_speed_test_carries_both_markers() -> None:
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    node = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "test_speed_on_60000_characters"
    )
    markers = {ast.unparse(decorator) for decorator in node.decorator_list}

    assert markers == {"pytest.mark.timing", "pytest.mark.real_model"}


@pytest.mark.timing
@pytest.mark.real_model
def test_speed_on_60000_characters() -> None:
    text = speed_text()
    detector = PresidioDetector()
    started = time.perf_counter()
    first = detector.find(text)
    load_and_first_find_seconds = time.perf_counter() - started
    started = time.perf_counter()
    second = detector.find(text)
    second_find_seconds = time.perf_counter() - started
    windows = len(plan_windows(text))
    print(
        f"load_and_first_find_seconds={load_and_first_find_seconds:.3f} "
        f"second_find_seconds={second_find_seconds:.3f} "
        f"characters=60000 windows={windows}"
    )

    assert isinstance(first, tuple)
    assert isinstance(second, tuple)
