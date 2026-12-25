"""Tests for the parts of the packaged-app check that need no packaged app (S12C-M1-T8)."""

import importlib.metadata
import importlib.util
import shutil
import sys
from pathlib import Path
from types import ModuleType

import pytest

pytest.importorskip("psutil", reason="psutil comes with the package group")

CHECK_APP = Path(__file__).resolve().parents[1] / "check_app.py"


@pytest.fixture
def check_app(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    spec = importlib.util.spec_from_file_location("installer_check_app", CHECK_APP)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def _ship_nupunkt(internal: Path) -> Path:
    """Copy a small installed package into a stand-in for the packaged folder."""
    package = importlib.metadata.distribution("nupunkt").locate_file("nupunkt")
    target = internal / "nupunkt"
    shutil.copytree(str(package), target)
    return target


def test_a_whole_package_has_no_problem(check_app: ModuleType, tmp_path: Path) -> None:
    _ship_nupunkt(tmp_path)

    assert check_app.check_whole(tmp_path, "nupunkt") == []


def test_an_absent_and_a_changed_file_are_named(check_app: ModuleType, tmp_path: Path) -> None:
    package = _ship_nupunkt(tmp_path)
    (package / "py.typed").unlink(missing_ok=True)
    (package / "__init__.py").write_text("changed", encoding="utf-8")

    problems = check_app.check_whole(tmp_path, "nupunkt")

    assert "changed: nupunkt/__init__.py" in problems
    assert "absent: nupunkt/py.typed" in problems


def test_readline_is_named(check_app: ModuleType, tmp_path: Path) -> None:
    assert check_app.check_not_shipped(tmp_path) == []
    (tmp_path / "libreadline.so.8").write_bytes(b"x")

    assert check_app.check_not_shipped(tmp_path) == ["shipped: libreadline.so.8"]
