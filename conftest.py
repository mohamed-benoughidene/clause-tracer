"""Shared pytest options and the golden-file helper."""

import os
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import pytest
from hypothesis import settings


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--update-goldens",
        action="store_true",
        default=False,
        help="Rewrite golden files instead of comparing them.",
    )
    parser.addoption(
        "--record-ran",
        action="store",
        default=None,
        metavar="PATH",
        help="Append the node id of every test that finishes to PATH (one per line).",
    )
    parser.addoption(
        "--record-collected",
        action="store",
        default=None,
        metavar="PATH",
        help="Write the node id of every selected test to PATH (one per line).",
    )
    parser.addoption(
        "--reason-at-once",
        action="store_true",
        default=False,
        help="Print why a test failed when it fails, not only at the end of the run.",
    )


def _write_lines(path: Path, lines: list[str], mode: Literal["w", "a"]) -> None:
    """Write node ids one per line, in UTF-8 with \\n line endings."""
    with path.open(mode, encoding="utf-8", newline="\n") as handle:
        for line in lines:
            handle.write(line + "\n")


class NodeRecorder:
    """Records the selected and the finished tests for scripts/check_test_parts.py."""

    def __init__(self, ran_path: Path | None, collected_path: Path | None) -> None:
        self.ran_path = ran_path
        self.collected_path = collected_path

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        """Runs after deselection, so the file holds the tests that will run."""
        if self.collected_path is not None:
            _write_lines(
                self.collected_path,
                [item.nodeid for item in session.items],
                "w",
            )

    def pytest_runtest_logfinish(self, nodeid: str, location: tuple[str, int | None, str]) -> None:
        """Appends each id as its test ends, so a killed run leaves a true record."""
        if self.ran_path is not None:
            _write_lines(self.ran_path, [nodeid], "a")


class ReasonAtOnce:
    """Prints the reason of a failure at once: a cancelled run never gets to its summary."""

    def __init__(self, config: pytest.Config) -> None:
        self.config = config  # it has no terminal writer yet

    @pytest.hookimpl(trylast=True)
    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if not report.failed:
            return
        writer = self.config.get_terminal_writer()
        writer.line()
        writer.sep("-", f"{report.nodeid} failed ({report.when})")
        writer.line(report.longreprtext)
        for title, text in report.sections:
            writer.sep("-", title)
            writer.line(text.rstrip())
        writer.sep("-")
        writer.flush()


def pytest_configure(config: pytest.Config) -> None:
    if config.getoption("--reason-at-once"):
        config.pluginmanager.register(ReasonAtOnce(config), "clause-tracer-reason-at-once")
    ran_option = config.getoption("--record-ran")
    collected_option = config.getoption("--record-collected")
    if ran_option is None and collected_option is None:
        return
    ran_path = Path(ran_option) if ran_option is not None else None
    collected_path = Path(collected_option) if collected_option is not None else None
    if ran_path is not None:
        _write_lines(ran_path, [], "w")  # start empty, so a re-run never doubles the ids
    config.pluginmanager.register(
        NodeRecorder(ran_path, collected_path), "clause-tracer-node-recorder"
    )


def compare_or_update(path: Path, actual: str, *, update: bool) -> None:
    """Compare actual text with a golden file, or rewrite the file."""

    if update:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(actual, encoding="utf-8", newline="")
        return
    if not path.exists():
        raise AssertionError(
            f"{path.name} is missing. Run pytest with --update-goldens, then read the file."
        )
    with path.open(encoding="utf-8", newline="") as handle:
        expected = handle.read()
    assert actual == expected


@pytest.fixture
def golden_compare() -> Callable[..., None]:
    """The helper itself, for tests that choose the update flag."""

    return compare_or_update


@pytest.fixture
def check_golden(request: pytest.FixtureRequest) -> Callable[[Path, str], None]:
    """A checker that follows the command line's --update-goldens flag."""

    def check(path: Path, actual: str) -> None:
        compare_or_update(
            path,
            actual,
            update=request.config.getoption("--update-goldens"),
        )

    return check


settings.register_profile("clause_tracer", deadline=None)
settings.register_profile(
    "nightly", max_examples=2000, derandomize=False, deadline=None, database=None
)


def load_hypothesis_profile() -> None:
    """Load the profile named by `HYPOTHESIS_PROFILE`, or `clause_tracer` when it is not set."""
    settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE") or "clause_tracer")


load_hypothesis_profile()
