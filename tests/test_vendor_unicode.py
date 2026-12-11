"""Tests for the vendored Unicode data and its generator (S8-M8-T2)."""

import hashlib
import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE = ROOT / "src" / "clause_tracer" / "core"
DATA = CORE / "data"
GENERATED = CORE / "_lookalike_data.py"
NOTICES = ROOT / "THIRD_PARTY_NOTICES.md"
SCRIPT = ROOT / "scripts" / "vendor_unicode.py"

VENDORED = ("Scripts.txt", "confusables.txt")


def _load_generator() -> object:
    spec = importlib.util.spec_from_file_location("vendor_unicode", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["vendor_unicode"] = module
    spec.loader.exec_module(module)
    return module


def _header_and_body(name: str) -> tuple[str, bytes]:
    raw = (DATA / name).read_bytes()
    header, _, body = raw.partition(b"\n")
    return header.decode("utf-8"), body


def test_vendored_files_say_unicode_18() -> None:
    scripts = (DATA / "Scripts.txt").read_text(encoding="utf-8")
    confusables = (DATA / "confusables.txt").read_text(encoding="utf-8")
    assert "# Scripts-18.0.0.txt" in scripts
    assert "# Version: 18.0.0" in confusables


def test_vendored_hash_line_matches_the_file_body() -> None:
    for name in VENDORED:
        header, body = _header_and_body(name)
        assert hashlib.sha256(body).hexdigest() in header, name


def test_generated_data_equals_what_the_script_writes(tmp_path: Path) -> None:
    generator = _load_generator()
    written = tmp_path / "_lookalike_data.py"

    generator.write_data(written)  # type: ignore[attr-defined]

    assert written.read_bytes() == GENERATED.read_bytes()


def test_vendored_header_carries_the_unicode_terms_line() -> None:
    for name in VENDORED:
        text = (DATA / name).read_text(encoding="utf-8")
        assert "https://www.unicode.org/terms_of_use.html" in text, name


def test_the_notice_names_both_files() -> None:
    notice = NOTICES.read_text(encoding="utf-8")
    assert "Scripts.txt" in notice
    assert "confusables.txt" in notice


def test_core_data_holds_only_the_expected_files() -> None:
    assert {path.name for path in DATA.iterdir()} == set(VENDORED)


def test_generated_module_is_formatted() -> None:
    result = subprocess.run(
        (sys.executable, "-m", "ruff", "format", "--check", str(GENERATED)),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
