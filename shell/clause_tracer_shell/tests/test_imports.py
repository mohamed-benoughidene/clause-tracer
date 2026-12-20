"""The shell and the engine share only the protocol: no shell code imports the engine.

The import contracts in `pyproject.toml` cover `clause_tracer`; this test covers
the second package, `clause_tracer_shell` (ADR 0009).
"""

import ast
from pathlib import Path
from typing import Final

SHELL_ROOT: Final = Path(__file__).resolve().parents[1]
TESTS_ROOT: Final = Path(__file__).resolve().parent

# Test files under tests/ that may import the engine, each with a reason in its own file.
ALLOWED_TEST_FILES: Final[frozenset[str]] = frozenset(
    {"test_wire.py", "test_allowed.py", "real_engine.py", "test_real_engine.py"}
)


def _engine_imports(path: Path) -> set[str]:
    """The names of the engine that this file imports."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "clause_tracer" or alias.name.startswith("clause_tracer."):
                    names.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module == "clause_tracer" or module.startswith("clause_tracer."):
                names.add(module)
    return names


def _python_files() -> list[Path]:
    return sorted(SHELL_ROOT.rglob("*.py"))


def _is_test_file(path: Path) -> bool:
    return TESTS_ROOT in path.parents


def test_shell_code_does_not_import_the_engine() -> None:
    offenders = {
        str(path.relative_to(SHELL_ROOT)): sorted(_engine_imports(path))
        for path in _python_files()
        if not _is_test_file(path) and _engine_imports(path)
    }

    assert offenders == {}


def test_only_listed_test_files_import_the_engine() -> None:
    offenders = {
        path.name: sorted(_engine_imports(path))
        for path in _python_files()
        if _is_test_file(path) and path.name not in ALLOWED_TEST_FILES and _engine_imports(path)
    }

    assert offenders == {}


def test_the_allow_list_has_no_stale_name() -> None:
    for name in ALLOWED_TEST_FILES:
        path = TESTS_ROOT / name
        assert path.is_file(), f"{name} is listed but does not exist"
        assert _engine_imports(path), f"{name} is listed but imports no engine module"
