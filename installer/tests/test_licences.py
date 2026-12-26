"""Tests for the licences list of the installed app (S12C-M8-T1)."""

import importlib.metadata
import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

INSTALLER = Path(__file__).resolve().parents[1]
PAGE = INSTALLER.parent / "shell" / "pages" / "licences.html"


@pytest.fixture
def licences(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    spec = importlib.util.spec_from_file_location("installer_licences", INSTALLER / "licences.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "installer_licences", module)
    spec.loader.exec_module(module)
    return module


def _file_of(package: str, end: str) -> str:
    distribution = importlib.metadata.distribution(package)
    file = next(file for file in distribution.files or () if str(file).endswith(end))
    return str(distribution.locate_file(file))


def test_a_file_belongs_to_its_package(licences: ModuleType) -> None:
    paths = [_file_of("pikepdf", "pikepdf/__init__.py"), str(json.__file__), str(PAGE)]

    owners = licences.owners_of(paths)

    assert owners.packages == {"pikepdf"}
    assert owners.unknown == []


def test_a_file_that_belongs_to_nobody_stops_the_build(
    licences: ModuleType, tmp_path: Path
) -> None:
    stranger = tmp_path / "libstranger.so"
    stranger.write_bytes(b"")

    with pytest.raises(SystemExit, match="libstranger"):
        licences.collect([str(stranger)])


def test_a_package_with_no_licence_text_stops_the_build(
    licences: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(licences, "MISSING_TEXTS", {})
    monkeypatch.setattr(licences, "check_allowed", lambda _packages: None)
    monkeypatch.setattr(
        licences, "package_entry", lambda name, real=licences.package_entry: real("proxy-tools")
    )

    with pytest.raises(SystemExit, match="no licence text for proxy"):
        licences.collect([])


def test_a_licence_that_is_not_allowed_stops_the_build(
    licences: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    licences.check_allowed(["pikepdf", "certifi"])
    monkeypatch.setattr(licences.check_licences, "licence_text", lambda _name: "GPL-3.0-only")

    with pytest.raises(SystemExit, match="pikepdf: GPL-3.0-only"):
        licences.check_allowed(["pikepdf"])


@pytest.mark.parametrize("name", ["pikepdf", "certifi", "tqdm"])
def test_the_full_mpl_text_and_a_source_come_with_each_mpl_package(
    licences: ModuleType, name: str
) -> None:
    entry = licences.package_entry(name)

    assert any("Mozilla Public License Version 2.0" in text for _file, text in entry.texts)
    assert entry.source == f"https://pypi.org/project/{name}/{entry.version}/"


def test_the_libraries_inside_sqlcipher_and_the_fonts_are_there(licences: ModuleType) -> None:
    names = {entry.name for entry in licences.other_entries(())}

    assert {"SQLCipher community", "OpenSSL", "IBM Plex", "Bitstream Vera fonts"} <= names
    assert {"Python", "Remix Icon", "Sample contract"} <= names
    assert any(name.startswith("Unicode") for name in names)


def test_the_page_holds_every_entry_as_plain_text(licences: ModuleType, tmp_path: Path) -> None:
    entry = licences.Entry(
        name="pikepdf",
        version="1.2",
        licence="MPL-2.0",
        source="https://example.org/a?b=1&c=2",
        texts=(("LICENSE", "<script>alert(1)</script>"),),
    )
    target = tmp_path / "licences.html"

    licences.write_page([entry], PAGE, target)

    page = target.read_text(encoding="utf-8")
    assert "<summary>pikepdf · 1.2 · MPL-2.0</summary>" in page
    assert "Clause Tracer's licence does not limit your rights to pikepdf's" in page
    assert "<script>alert" not in page
    assert "runs from the source code" not in page
    assert licences.PLACE not in page


def test_the_folder_holds_each_text(licences: ModuleType, tmp_path: Path) -> None:
    licences.write_folder(licences.notices(), tmp_path)

    openssl = tmp_path / "OpenSSL"
    assert "Apache License" in (openssl / "01-THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert "Apache-2.0" in (openssl / "00-about.txt").read_text(encoding="utf-8")


def test_the_unicode_entry_holds_its_notice_and_the_whole_licence(licences: ModuleType) -> None:
    entry = next(one for one in licences.notices() if one.name.startswith("Unicode"))

    text = "".join(body for _file, body in entry.texts)
    assert "Unicode, Inc." in text
    assert "Permission is hereby granted" in text


def test_the_parts_list_holds_every_entry_and_no_date(licences: ModuleType, tmp_path: Path) -> None:
    entries = [licences.package_entry("pikepdf"), *licences.other_entries(())]

    target = licences.write_parts_list(entries, tmp_path)

    text = target.read_text(encoding="utf-8")
    document = json.loads(text)
    assert [part["name"] for part in document["components"]] == [entry.name for entry in entries]
    assert document["components"][0]["purl"].startswith("pkg:pypi/pikepdf@")
    assert "purl" not in document["components"][1]
    assert "timestamp" not in text
    assert licences.write_parts_list(entries, tmp_path).read_text(encoding="utf-8") == text


def test_the_parts_list_has_a_serial_number_of_its_own(
    licences: ModuleType, tmp_path: Path
) -> None:
    """GitHub's attestation refuses a list with no serial number, and it runs only on a tag."""
    entries = licences.other_entries(())
    numbers = []
    for part in (entries, entries[1:]):
        document = json.loads(licences.write_parts_list(part, tmp_path).read_text(encoding="utf-8"))
        assert document["bomFormat"] and document["specVersion"]
        numbers.append(document["serialNumber"])

    form = r"urn:uuid:[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"
    assert all(re.fullmatch(form, number) for number in numbers)
    assert numbers[0] != numbers[1]


def test_every_runtime_package_has_a_licence_text(licences: ModuleType) -> None:
    names = licences.check_licences.runtime_packages(INSTALLER.parent / "pyproject.toml")

    assert [name for name in names if not licences.package_entry(name).texts] == []


def test_the_public_suffix_list_has_its_own_entry(licences: ModuleType) -> None:
    owners = licences.owners_of([_file_of("tldextract", ".tld_set_snapshot")])

    entry = next(
        one for one in licences.other_entries(owners.system) if one.name == "Public Suffix List"
    )
    assert owners.packages == {"tldextract"}
    assert entry.licence == "MPL-2.0"
    assert any("Mozilla Public License Version 2.0" in text for _file, text in entry.texts)
    assert re.search(r"/blob/[0-9a-f]{40}/public_suffix_list\.dat$", entry.source)


def test_the_page_names_the_licence_that_the_text_holds(licences: ModuleType) -> None:
    entry = licences.package_entry("proxy-tools")

    assert entry.licence == "BSD-2-Clause"
    assert "The BSD License" in entry.texts[0][1]


def test_the_language_model_names_its_sources(licences: ModuleType) -> None:
    text = "".join(body for _file, body in licences.package_entry("en-core-web-md").texts)

    assert "WordNet 3.0 Copyright" in text
    assert text.count("* License:") >= 4


def test_pikepdf_names_the_libraries_inside_it(licences: ModuleType) -> None:
    files = " ".join(file for file, _text in licences.package_entry("pikepdf").texts)

    assert all(name in files for name in ("qpdf", "libjpeg-turbo", "openssl", "zlib"))


def test_no_text_of_a_font_that_is_left_out(licences: ModuleType) -> None:
    files = [file for file, _text in licences.package_entry("reportlab").texts]

    assert len(files) == 1
    assert not any("DarkGarden" in file for file in files)
