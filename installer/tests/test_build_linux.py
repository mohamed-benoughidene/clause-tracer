"""Tests for the pure parts of the Linux package builder (S12C-M2-T1)."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

BUILDER = Path(__file__).resolve().parents[1] / "build_linux.py"


@pytest.fixture
def builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("installer_build_linux", BUILDER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("listing", "package"),
    [
        ("libffi8:amd64: /usr/lib/x86_64-linux-gnu/libffi.so.8\n", "libffi8"),
        ("diversion by libc6 from: /lib/x.so\nlibc6:amd64: /usr/lib/x.so\n", "libc6"),
        ("lib32gcc-s1: /usr/lib32/libgcc_s.so.1\nlibgcc-s1:amd64: /l/libgcc_s.so.1\n", "libgcc-s1"),
        ("", None),
    ],
)
def test_package_of(builder: ModuleType, listing: str, package: str | None) -> None:
    assert builder.package_of(listing) == package


def test_newest_glibc_compares_numbers(builder: ModuleType) -> None:
    assert builder.newest_glibc(["GLIBC_2.9 GLIBC_2.34", "GLIBC_2.4"]) == "2.34"


def test_the_depends_line_is_sorted_and_has_no_gpl_readline(builder: ModuleType) -> None:
    assert list(builder.DEPENDS) == sorted(builder.DEPENDS)
    assert not [name for name in builder.DEPENDS if "readline" in name]


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such permissions")
def test_every_folder_gets_the_same_permissions(builder: ModuleType, tmp_path: Path) -> None:
    root = tmp_path / "deb"
    (root / "opt").mkdir(parents=True)
    # What a computer with the umask 0002 makes; the package holds the top folder too.
    root.chmod(0o775)
    (root / "opt").chmod(0o775)

    builder._settle(root, 1)

    assert [path.stat().st_mode & 0o777 for path in (root, root / "opt")] == [0o755, 0o755]
