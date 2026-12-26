"""Tests for the files of a release (S12C-M8-T4)."""

import hashlib
import importlib.util
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

INSTALLER = Path(__file__).resolve().parents[1]
ROOT = INSTALLER.parent
SOURCE = b"the source archive"
LOCK = (
    '[[package]]\nname = "pikepdf"\n'
    'sdist = { url = "https://files.pythonhosted.org/x/pikepdf-1.2.tar.gz", '
    f'hash = "sha256:{hashlib.sha256(SOURCE).hexdigest()}" }}\n'
)


@pytest.fixture
def release() -> ModuleType:
    spec = importlib.util.spec_from_file_location("release_files", INSTALLER / "release_files.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def made(release: ModuleType, tmp_path: Path) -> Path:
    downloads = tmp_path / "downloads"
    downloads.mkdir()
    for name in release.download_names("0.9.0"):
        (downloads / name).write_bytes(name.encode())
    (tmp_path / "uv.lock").write_text(LOCK, encoding="utf-8")
    return tmp_path


def _gather(release: ModuleType, folder: Path, source: bytes = SOURCE) -> Path:
    out = folder / "release"
    release.gather(
        "0.9.0",
        folder / "downloads",
        out,
        lock=folder / "uv.lock",
        get=lambda _url: source,
    )
    return out


def test_the_folder_holds_every_file_with_its_checksum(release: ModuleType, made: Path) -> None:
    out = _gather(release, made)

    names = {path.name for path in out.iterdir()}
    sums = (out / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    assert len(names) == 7
    assert {line.split("  ")[1] for line in sums} == names - {"SHA256SUMS"}
    for line in sums:
        digest, name = line.split("  ")
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
    if sys.platform == "linux":
        subprocess.run(["sha256sum", "--check", "SHA256SUMS"], cwd=out, check=True)


def test_a_missing_or_a_foreign_download_stops_it(release: ModuleType, made: Path) -> None:
    extra = made / "downloads" / "clause-tracer-0.8.0-windows-setup.exe"
    extra.write_bytes(b"old")
    with pytest.raises(SystemExit, match=r"0\.8\.0"):
        _gather(release, made)
    extra.unlink()
    next((made / "downloads").glob("*.deb")).unlink()
    with pytest.raises(SystemExit, match="expected"):
        _gather(release, made)


def test_another_source_archive_stops_it(release: ModuleType, made: Path) -> None:
    with pytest.raises(SystemExit, match="pikepdf"):
        _gather(release, made, source=b"something else")


def test_the_lock_file_names_the_source_of_pikepdf(release: ModuleType) -> None:
    url, digest = release.source_of_pikepdf(ROOT / "uv.lock")

    assert re.fullmatch(r"https://files\.pythonhosted\.org/.+/pikepdf-[\d.]+\.tar\.gz", url)
    assert re.fullmatch(r"[0-9a-f]{64}", digest)


def test_the_words_name_the_real_files(release: ModuleType, made: Path) -> None:
    notes = _gather(release, made).with_suffix(".md").read_text(encoding="utf-8")

    assert "{version}" not in notes
    for name in release.download_names("0.9.0"):
        assert name in notes
