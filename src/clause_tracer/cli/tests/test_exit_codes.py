"""The exit codes (S6-M4-T6, I12)."""

from pathlib import Path

import clause_tracer.core
from clause_tracer.cli.exit_codes import ExitCode, exit_code_for
from clause_tracer.core import ClauseTracerError, DetectorError
from clause_tracer.core.tests.owner_tables import as_int, as_str, load_table

TABLE = Path(__file__).parent / "tables" / "exit_codes.toml"
CASE_KEYS = frozenset({"id", "error", "exit"})
REQUIRED = frozenset({"id", "error", "exit"})

_TABLE = load_table(TABLE, case_keys=CASE_KEYS, required=REQUIRED)


def _leaf_error_names() -> set[str]:
    """Every error class with no subclass of its own, plus RuntimeError."""

    found: set[str] = set()

    def walk(error_type: type[ClauseTracerError]) -> None:
        children = [
            child
            for child in error_type.__subclasses__()
            if child.__module__ == "clause_tracer.core.errors"
        ]
        if not children:
            if error_type.__module__ == "clause_tracer.core.errors":
                found.add(error_type.__name__)
            return
        for child in children:
            walk(child)

    walk(ClauseTracerError)
    found.add("RuntimeError")
    return found


def test_exit_codes_match_the_owner_table() -> None:
    for case in _TABLE.cases:
        name = as_str(case["error"], f"case {case['id']} error")
        expected = as_int(case["exit"], f"case {case['id']} exit")
        error = RuntimeError() if name == "RuntimeError" else getattr(clause_tracer.core, name)()
        assert exit_code_for(error) == expected, case["id"]


def test_every_error_has_a_row() -> None:
    names = {as_str(case["error"], f"case {case['id']} error") for case in _TABLE.cases}
    assert names == _leaf_error_names()


def test_values_are_fixed() -> None:
    assert [(member.name, member.value) for member in ExitCode] == [
        ("OK", 0),
        ("BUG", 1),
        ("USAGE", 2),
        ("INPUT_FILE", 3),
        ("MODEL_SERVICE", 4),
        ("LOCAL", 5),
        ("INTERRUPTED", 6),
    ]


def test_detector_error_exits_5() -> None:
    assert exit_code_for(DetectorError({"reason": "engine_failed"})) is ExitCode.LOCAL
