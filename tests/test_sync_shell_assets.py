"""Tests for scripts/sync_shell_assets.py (S12B-M2-T1)."""

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "sync_shell_assets.py"

_spec = importlib.util.spec_from_file_location("sync_shell_assets", SCRIPT)
assert _spec is not None and _spec.loader is not None
sync_assets = importlib.util.module_from_spec(_spec)
sys.modules["sync_shell_assets"] = sync_assets
_spec.loader.exec_module(sync_assets)


def _make_source(root: Path) -> Path:
    """A prototype-like folder holding every listed asset."""
    source = root / "prototype"
    source.mkdir()
    for number, name in enumerate(sync_assets.ASSET_NAMES):
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        (source / name).write_bytes(f"asset {number}\n".encode())
    return source


def test_sync_copies_every_listed_file(tmp_path: Path) -> None:
    source = _make_source(tmp_path)
    target = tmp_path / "assets"

    sync_assets.sync(source, target)

    for name in sync_assets.ASSET_NAMES:
        assert (target / name).read_bytes() == (source / name).read_bytes()


def test_check_passes_when_equal(tmp_path: Path) -> None:
    source = _make_source(tmp_path)
    target = tmp_path / "assets"
    sync_assets.sync(source, target)

    assert sync_assets.check(source, target) == []


def test_check_fails_when_a_copy_differs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _make_source(tmp_path)
    target = tmp_path / "assets"
    sync_assets.sync(source, target)
    changed = sync_assets.ASSET_NAMES[0]
    (target / changed).write_bytes(b"one byte changed\n")
    monkeypatch.setattr(sync_assets, "SOURCE_DIR", source)
    monkeypatch.setattr(sync_assets, "TARGET_DIR", target)

    assert sync_assets.main(["--check"]) == 1

    assert changed in capsys.readouterr().out.splitlines()
