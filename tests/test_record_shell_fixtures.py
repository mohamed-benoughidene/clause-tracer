"""Tests for the shell fixture recorder (S12B-M3-T1)."""

import importlib.util
import sys
from pathlib import Path, PureWindowsPath

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "record_shell_fixtures.py"

_spec = importlib.util.spec_from_file_location("record_shell_fixtures", SCRIPT)
assert _spec is not None and _spec.loader is not None
recorder = importlib.util.module_from_spec(_spec)
sys.modules["record_shell_fixtures"] = recorder
_spec.loader.exec_module(recorder)

NAMES = (
    "get_review_done.json",
    "get_review_draft.json",
    "get_review_ready.json",
    "get_settings.json",
    "list_playbooks.json",
    "list_reviews.json",
)


def test_recording_twice_gives_the_same_bytes(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    recorder.record(first)
    recorder.record(second)

    assert tuple(sorted(one.name for one in first.iterdir())) == NAMES
    for name in NAMES:
        assert (first / name).read_bytes() == (second / name).read_bytes()


def test_a_windows_folder_is_replaced_in_the_json_text() -> None:
    folder = PureWindowsPath(r"C:\Temp\run1")

    text = recorder._as_text({"data_dir": str(folder / "data")}, folder)

    assert '"DATA"' in text
