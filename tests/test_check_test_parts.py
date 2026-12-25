"""Tests for the test-parts check script."""

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_test_parts.py"

_spec = importlib.util.spec_from_file_location("check_test_parts", SCRIPT)
assert _spec is not None and _spec.loader is not None
parts = importlib.util.module_from_spec(_spec)
sys.modules["check_test_parts"] = parts
_spec.loader.exec_module(parts)


def _write(path: Path, ids: list[str]) -> Path:
    path.write_text("".join(f"{test_id}\n" for test_id in ids), encoding="utf-8")
    return path


def test_parse_ids_skips_blank_lines() -> None:
    assert parts.parse_ids("a::one\n\nb::two\n") == ["a::one", "b::two"]


def test_success_prints_count_and_returns_zero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    collected = _write(tmp_path / "collected.txt", ["t::a", "t::b", "t::c"])
    cli = _write(tmp_path / "cli.ran", ["t::a"])
    shell = _write(tmp_path / "shell.ran", ["t::b"])
    rest = _write(tmp_path / "rest.ran", ["t::c"])
    assert parts.main([str(collected), str(cli), str(shell), str(rest)]) == 0
    assert capsys.readouterr().out == "test parts: ok (3 tests)\n"


def test_collected_test_that_ran_nowhere_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    collected = _write(tmp_path / "collected.txt", ["t::a", "t::b"])
    cli = _write(tmp_path / "cli.ran", ["t::a"])
    rest = _write(tmp_path / "rest.ran", [])
    assert parts.main([str(collected), str(cli), str(rest)]) == 1
    out = capsys.readouterr().out
    assert "collected but ran in no part: 1" in out
    assert "  t::b" in out


def test_ran_test_that_was_not_collected_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    collected = _write(tmp_path / "collected.txt", ["t::a"])
    cli = _write(tmp_path / "cli.ran", ["t::a", "t::ghost"])
    rest = _write(tmp_path / "rest.ran", [])
    assert parts.main([str(collected), str(cli), str(rest)]) == 1
    out = capsys.readouterr().out
    assert "ran but was not collected: 1" in out
    assert "  t::ghost" in out


def test_test_run_twice_in_one_part_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    collected = _write(tmp_path / "collected.txt", ["t::a"])
    cli = _write(tmp_path / "cli.ran", ["t::a", "t::a"])
    rest = _write(tmp_path / "rest.ran", [])
    assert parts.main([str(collected), str(cli), str(rest)]) == 1
    assert "ran more than once, in one part or in two: 1" in capsys.readouterr().out


def test_test_run_in_two_parts_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    collected = _write(tmp_path / "collected.txt", ["t::a"])
    cli = _write(tmp_path / "cli.ran", ["t::a"])
    rest = _write(tmp_path / "rest.ran", ["t::a"])
    assert parts.main([str(collected), str(cli), str(rest)]) == 1
    assert "ran more than once, in one part or in two: 1" in capsys.readouterr().out


def test_empty_collection_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    collected = _write(tmp_path / "collected.txt", [])
    cli = _write(tmp_path / "cli.ran", [])
    assert parts.main([str(collected), str(cli)]) == 1
    assert "no tests were collected" in capsys.readouterr().out


def test_missing_file_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    collected = _write(tmp_path / "collected.txt", ["t::a"])
    missing = tmp_path / "rest.ran"
    assert parts.main([str(collected), str(missing)]) == 1
    assert f"missing file: {missing}" in capsys.readouterr().out


def test_at_most_twenty_ids_are_printed(capsys: pytest.CaptureFixture[str]) -> None:
    collected = [f"t::{n:02d}" for n in range(25)]
    problems = parts.find_problems(collected, [[]])
    assert [problem.message for problem in problems] == ["collected but ran in no part"]
    lines = parts.describe(problems[0])
    assert lines[0] == "collected but ran in no part: 25"
    assert len(lines) == 1 + 20 + 1
    assert lines[-1] == "  ... and 5 more"


def test_find_problems_reports_nothing_when_parts_match() -> None:
    assert parts.find_problems(["t::a", "t::b"], [["t::a"], ["t::b"]]) == []
