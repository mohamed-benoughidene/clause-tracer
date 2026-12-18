"""Write the report file safely (S11-M6-T3)."""

import os
import stat
import sys
from pathlib import Path

import pytest

from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.report_file import write_report_file


def test_it_writes_the_bytes(tmp_path: Path) -> None:
    path = tmp_path / "report.pdf"

    write_report_file(path, b"%PDF-one", force=False)

    assert path.read_bytes() == b"%PDF-one"


def test_it_refuses_a_second_write_without_force(tmp_path: Path) -> None:
    path = tmp_path / "report.pdf"
    write_report_file(path, b"%PDF-one", force=False)

    with pytest.raises(CommandRefused) as caught:
        write_report_file(path, b"%PDF-two", force=False)

    assert caught.value.key == "report_exists"
    assert path.read_bytes() == b"%PDF-one"


def test_force_replaces_the_file(tmp_path: Path) -> None:
    path = tmp_path / "report.pdf"
    write_report_file(path, b"%PDF-one", force=False)

    write_report_file(path, b"%PDF-two", force=True)

    assert path.read_bytes() == b"%PDF-two"


def test_a_missing_folder_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "no-such-folder" / "report.pdf"

    with pytest.raises(CommandRefused) as caught:
        write_report_file(path, b"%PDF", force=False)

    assert caught.value.key == "report_folder_missing"
    assert not path.exists()


def test_no_temporary_file_is_left(tmp_path: Path) -> None:
    path = tmp_path / "report.pdf"
    write_report_file(path, b"%PDF-one", force=False)
    assert list(tmp_path.glob(".report-*")) == []

    with pytest.raises(CommandRefused):
        write_report_file(path, b"%PDF-two", force=False)
    assert list(tmp_path.glob(".report-*")) == []


def test_a_failed_write_leaves_the_old_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "report.pdf"
    path.write_bytes(b"%PDF-old")

    def refuse_replace(source: object, target: object) -> None:
        raise OSError("the disk said no")

    monkeypatch.setattr(os, "replace", refuse_replace)
    with pytest.raises(OSError):
        write_report_file(path, b"%PDF-new", force=True)

    assert path.read_bytes() == b"%PDF-old"
    assert list(tmp_path.glob(".report-*")) == []


@pytest.mark.skipif(sys.platform == "win32", reason="file modes are a POSIX rule")
def test_the_file_is_private_on_posix(tmp_path: Path) -> None:
    path = tmp_path / "report.pdf"

    write_report_file(path, b"%PDF", force=False)

    assert stat.S_IMODE(path.stat().st_mode) & 0o077 == 0
