"""Tests for the licence check script (ADR 0007 action item 2)."""

import importlib.util
import sys
from email.message import Message
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_licences.py"

_spec = importlib.util.spec_from_file_location("check_licences", SCRIPT)
assert _spec is not None and _spec.loader is not None
licences = importlib.util.module_from_spec(_spec)
sys.modules["check_licences"] = licences
_spec.loader.exec_module(licences)


@pytest.mark.parametrize(
    ("name", "text", "expected"),
    [
        ("a", "MIT", True),
        ("a", "BSD-3-Clause", True),
        ("a", "Apache-2.0", True),
        ("a", "Apache-2.0 OR BSD-2-Clause", True),
        ("a", "BSD-3-Clause, Apache-2.0, dependency licenses", False),
        ("pypdfium2", "BSD-3-Clause, Apache-2.0, dependency licenses", True),
        ("pypdfium2", "GPL-3.0-only", False),
        ("a", "MIT AND Apache-2.0", True),
        ("cffi", "MIT-0", True),
        ("a", "GPL-3.0-only OR MIT", True),
        ("a", "MIT AND GPL-3.0-only", False),
        ("a", "GPL-3.0-only AND MIT", False),
        ("a", "BSD-3-Clause, GPL-3.0-only", False),
        ("a", "MIT; AGPL-3.0", False),
        ("a", "GPL-3.0-only AND (BSD-3-Clause OR MIT OR Apache-2.0)", False),
        ("a", "GPL-3.0-only", False),
        ("a", "MPL-2.0", False),
        ("a", "unknown", False),
        ("a", "", False),
        ("pikepdf", "MPL-2.0", True),
        ("pikepdf", "GPL-3.0-only", False),
        ("pillow", "MIT-CMU", True),
        ("pillow", "MIT", False),
        ("typing-extensions", "PSF-2.0", True),
        ("pygobject", "GNU Lesser General Public License v2.1 (LGPLv2.1)", True),
        ("pycairo", "GPL-3.0-only", False),
    ],
)
def test_is_allowed(name: str, text: str, expected: bool) -> None:
    assert licences.is_allowed(name, text) is expected


_NEW_PERMISSIVE_TEXTS = (
    "BSD",
    "Apache 2.0",
    "ISC",
    "ISC License",
    "0BSD",
    "Zlib",
    "CC0-1.0",
    "CNRI-Python",
    "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0",
    "Apache-2.0 AND CNRI-Python",
)


@pytest.mark.parametrize("text", _NEW_PERMISSIVE_TEXTS)
def test_new_permissive_texts_are_allowed(text: str) -> None:
    assert licences.is_allowed("x", text) is True


def test_certifi_and_tqdm_are_allowed_by_name() -> None:
    assert licences.is_allowed("certifi", "MPL-2.0") is True
    assert licences.is_allowed("tqdm", "MPL-2.0 AND MIT") is True
    assert licences.is_allowed("certifi", "MIT") is False
    assert licences.is_allowed("somepackage", "MPL-2.0") is False


def test_licence_text_reads_a_classifier(monkeypatch: pytest.MonkeyPatch) -> None:
    metadata = Message()
    metadata["Classifier"] = "License :: OSI Approved :: MIT License"

    class FakeDistribution:
        def __init__(self, message: Message) -> None:
            self.metadata = message

    monkeypatch.setattr(
        licences.importlib.metadata,
        "distribution",
        lambda _name: FakeDistribution(metadata),
    )

    assert licences.licence_text("a") == "MIT License"


def test_main_fails_on_an_offender(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(licences, "runtime_packages", lambda _pyproject: ("a", "b"))
    monkeypatch.setattr(
        licences, "licence_text", lambda name: "MIT" if name == "a" else "GPL-3.0-only"
    )

    assert licences.main() == 1
    assert capsys.readouterr().out == "b GPL-3.0-only\n"


class _FakeInstalled:
    def __init__(self, requires: list[str]) -> None:
        self.requires = requires


def _write_pyproject(folder: Path, *dependencies: str) -> Path:
    listed = ", ".join(f"'{dependency}'" for dependency in dependencies)
    pyproject = folder / "pyproject.toml"
    pyproject.write_text(f"[project]\ndependencies = [{listed}]\n", encoding="utf-8")
    return pyproject


def _write_pyproject_with_shell(folder: Path, *packages: str) -> Path:
    listed = ", ".join(f"'{package}'" for package in packages)
    pyproject = folder / "pyproject.toml"
    pyproject.write_text(
        f"[project]\ndependencies = []\n[dependency-groups]\nshell = [{listed}]\n",
        encoding="utf-8",
    )
    return pyproject


def test_shell_group_is_checked(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        licences.importlib.metadata,
        "distribution",
        lambda _name: _FakeInstalled([]),
    )
    pyproject = _write_pyproject_with_shell(tmp_path, "pywebview==6.2.1")

    assert licences.runtime_packages(pyproject) == ("pywebview",)


def test_missing_shell_package_is_an_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def missing(name: str) -> _FakeInstalled:
        raise licences.importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(licences.importlib.metadata, "distribution", missing)
    pyproject = _write_pyproject_with_shell(tmp_path, "pywebview==6.2.1")

    with pytest.raises(SystemExit) as raised:
        licences.runtime_packages(pyproject)

    assert str(raised.value) == "licences: pywebview is not installed"


def test_runtime_packages_follows_dependencies_and_extras(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    requires = {
        "a": ["b"],
        "b": ["z"],
        "z": ['c; extra == "fast"', 'd; extra == "slow"'],
    }
    monkeypatch.setattr(
        licences.importlib.metadata,
        "distribution",
        lambda name: _FakeInstalled(requires.get(name, [])),
    )
    pyproject = _write_pyproject(tmp_path, "z[fast]", "a", 'old; python_version < "3"')

    assert licences.runtime_packages(pyproject) == ("a", "b", "c", "z")


def test_runtime_packages_names_a_missing_package(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def missing(name: str) -> _FakeInstalled:
        raise licences.importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(licences.importlib.metadata, "distribution", missing)
    pyproject = _write_pyproject(tmp_path, "a")

    with pytest.raises(SystemExit) as raised:
        licences.runtime_packages(pyproject)

    assert str(raised.value) == "licences: a is not installed"


class _FakeWithLicenceFile:
    def __init__(self, text: str | None) -> None:
        self.metadata = Message()
        self.metadata["License-File"] = "LICENSE"
        self._text = text

    def read_text(self, path: str) -> str | None:
        return self._text if path == "licenses/LICENSE" else None


def _fake_with_licence_file(text: str | None) -> _FakeWithLicenceFile:
    return _FakeWithLicenceFile(text)


def _installed_zlib_text() -> str:
    text = importlib.metadata.distribution("sqlcipher3").read_text("licenses/LICENSE")
    assert text is not None
    return text


def test_sqlcipher3_licence_file_is_zlib() -> None:
    assert licences.licence_text("sqlcipher3") == "Zlib"
    assert licences.is_allowed("sqlcipher3", "Zlib") is True


def test_crlf_licence_file_still_matches(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _fake_with_licence_file(_installed_zlib_text().replace("\n", "\r\n"))
    monkeypatch.setattr(licences.importlib.metadata, "distribution", lambda _name: fake)

    assert licences.licence_text("sqlcipher3") == "Zlib"


def test_changed_licence_file_is_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _fake_with_licence_file(_installed_zlib_text() + "Extra term.\n")
    monkeypatch.setattr(licences.importlib.metadata, "distribution", lambda _name: fake)

    assert licences.licence_text("sqlcipher3") == "unknown"


def test_missing_licence_file_is_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _fake_with_licence_file(None)
    monkeypatch.setattr(licences.importlib.metadata, "distribution", lambda _name: fake)

    assert licences.licence_text("sqlcipher3") == "unknown"


def test_hash_applies_only_to_named_packages(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _fake_with_licence_file(_installed_zlib_text())
    monkeypatch.setattr(licences.importlib.metadata, "distribution", lambda _name: fake)

    assert licences.licence_text("other") == "unknown"


def test_clr_loader_is_named_with_a_pinned_licence_file(monkeypatch: pytest.MonkeyPatch) -> None:
    assert licences.NAMED_EXCEPTIONS["clr-loader"] == "MIT"
    assert len(licences.LICENCE_FILE_SHA256["clr-loader"]) == 64
    fake = _fake_with_licence_file("Some other licence.\n")
    monkeypatch.setattr(licences.importlib.metadata, "distribution", lambda _name: fake)

    assert licences.licence_text("clr-loader") == "unknown"
