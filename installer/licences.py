"""Work out whose work is in the installed app, for the licences page (S12C-M8-T1, ADR 0016).

Input:   the paths of every file that PyInstaller puts into the app.
Output:  one entry for each library, font, icon set and data file, with its licence texts.
Effects: `write_page`, `write_folder` and `write_parts_list` write files. Nothing goes online.

Every file must belong to an installed package, to Python, to this repo, or to a short list
here. A file that belongs to nobody stops the build, so the page can't miss one.
"""

import html
import importlib.metadata
import json
import re
import sys
import sysconfig
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

ROOT: Final = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_licences  # noqa: E402

TEXTS: Final = ROOT / "installer" / "licences"
PLACE: Final = "<!-- the build puts the list here -->"
# The runtime of Visual C++, which Microsoft lets an app carry.
MICROSOFT_RUNTIME: Final = ("msvcp140", "vcruntime140", "concrt140")
LICENCE_WORDS: Final = ("licen", "copying", "notice", "authors", "copyright")
# The packages whose licence asks for a way to their source (MPL-2.0 and LGPL-2.1).
SOURCE_ASKED: Final = ("pikepdf", "certifi", "tqdm", "pygobject", "pycairo", "public suffix list")
# A package with no licence text in its files, and the text from its own source archive.
MISSING_TEXTS: Final = {
    "proxy-tools": (TEXTS / "proxy-tools.txt",),
    "presidio-analyzer": (TEXTS / "presidio-analyzer.txt",),
    "pygobject": (TEXTS / "lgpl-2.1.txt",),
    "pycairo": (TEXTS / "pycairo.txt", TEXTS / "lgpl-2.1.txt", TEXTS / "mpl-1.1.txt"),
}
# The full text of the MPL-2.0 is in pikepdf; these two packages only name it.
MPL_ONLY_NAMED: Final = ("certifi", "tqdm")
# The list of domain endings inside tldextract, which has a licence of its own.
SUFFIX_LIST: Final = "tldextract/.tld_set_snapshot"
# These fonts stay out of the app (`clause-tracer.spec`), so their texts stay out too.
LEFT_OUT: Final = "reportlab/fonts/"
# A package that declares another licence than its source holds. The page names the text's.
CORRECTED: Final = {"proxy-tools": "BSD-2-Clause"}


@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    """One part of the app that somebody else made."""

    name: str
    version: str
    licence: str
    source: str
    texts: tuple[tuple[str, str], ...]
    note: str = ""
    # A Python package, so that a tool can look it up on PyPI.
    is_package: bool = False


@dataclass(slots=True)
class Owners:
    """Whose file each path is."""

    packages: set[str] = field(default_factory=set)
    system: set[str] = field(default_factory=set)
    unknown: list[str] = field(default_factory=list)


def _name(distribution: importlib.metadata.Distribution) -> str:
    return str(distribution.metadata["Name"]).lower().replace("_", "-")


def owners_of(paths: Iterable[str]) -> Owners:
    """Find the package of each file, by the file lists that the packages carry."""
    by_file: dict[Path, str] = {}
    for distribution in importlib.metadata.distributions():
        for file in distribution.files or ():
            by_file[Path(str(distribution.locate_file(file))).resolve()] = _name(distribution)
    python = {Path(sys.base_prefix).resolve(), Path(sysconfig.get_path("stdlib")).resolve()}
    windows = Path("C:/Windows")
    found = Owners()
    for text in paths:
        path = Path(text).resolve()
        package = by_file.get(path)
        is_ours = path.is_relative_to(ROOT) and "site-packages" not in path.parts
        if path.as_posix().endswith(SUFFIX_LIST):
            found.system.add("suffixes")
        if package is not None:
            found.packages.add(package)
        elif is_ours or any(path.is_relative_to(folder) for folder in python):
            continue
        elif path.name.startswith("libbz2.so"):
            found.system.add("bzip2")
        elif path.is_relative_to(windows) and path.name.lower().startswith(MICROSOFT_RUNTIME):
            found.system.add("microsoft")
        else:
            found.unknown.append(text)
    return found


def _texts_of(distribution: importlib.metadata.Distribution) -> tuple[tuple[str, str], ...]:
    """Every licence file of one package: by its name, or in its `licenses` folder."""
    texts = []
    for file in distribution.files or ():
        is_named = any(word in file.name.lower() for word in LICENCE_WORDS)
        is_in_folder = "licenses" in file.parts
        is_code = file.suffix in {".py", ".pyc", ".pyi", ".so", ".pyd"}
        path = Path(str(distribution.locate_file(file)))
        is_left_out = file.as_posix().startswith(LEFT_OUT)
        if (is_named or is_in_folder) and not (is_code or is_left_out) and path.is_file():
            texts.append((str(file), path.read_text(encoding="utf-8", errors="replace")))
    return tuple(texts)


def _mpl_text() -> tuple[tuple[str, str], ...]:
    """The full text of the MPL-2.0, which pikepdf carries."""
    texts = _texts_of(importlib.metadata.distribution("pikepdf"))
    return tuple(one for one in texts if "Mozilla Public License Version 2.0" in one[1])


def _suffix_list_entry() -> Entry:
    """The Public Suffix List, at the exact version that tldextract carries."""
    distribution = importlib.metadata.distribution("tldextract")
    text = Path(str(distribution.locate_file(SUFFIX_LIST))).read_text(encoding="utf-8")
    version = re.search(r"^// VERSION: (\S+)", text, re.MULTILINE)
    commit = re.search(r"^// COMMIT: ([0-9a-f]{40})", text, re.MULTILINE)
    if version is None or commit is None:
        raise SystemExit("licences: the public suffix list doesn't say its version")
    return Entry(
        name="Public Suffix List",
        version=version.group(1),
        licence="MPL-2.0",
        source=f"https://github.com/publicsuffix/list/blob/{commit.group(1)}/public_suffix_list.dat",
        texts=_mpl_text(),
        note="Inside tldextract.",
    )


def _source_of(distribution: importlib.metadata.Distribution) -> str:
    """The page of this exact version on PyPI, where its source archive is."""
    if _name(distribution) == "en-core-web-md":
        return "https://github.com/explosion/spacy-models"
    return f"https://pypi.org/project/{distribution.metadata['Name']}/{distribution.version}/"


def package_entry(name: str) -> Entry:
    """The entry of one installed package."""
    distribution = importlib.metadata.distribution(name)
    metadata = distribution.metadata
    texts = _texts_of(distribution)
    texts += tuple((path.name, path.read_text("utf-8")) for path in MISSING_TEXTS.get(name, ()))
    if name in MPL_ONLY_NAMED:
        texts += _mpl_text()
    declared = metadata.get("License-Expression") or metadata.get("License") or ""
    prefix = "License :: OSI Approved :: "
    named = [
        value.removeprefix(prefix)
        for value in metadata.get_all("Classifier") or ()
        if value.startswith(prefix)
    ]
    is_short = bool(declared) and len(declared) <= 200 and "\n" not in declared
    licence = declared if is_short else ", ".join(named) or "see the text"
    return Entry(
        name=str(metadata["Name"]),
        version=distribution.version,
        licence=CORRECTED.get(name, licence),
        source=_source_of(distribution),
        texts=texts,
        is_package=True,
    )


def notices() -> list[Entry]:
    """The parts that THIRD_PARTY_NOTICES.md names: SQLCipher, OpenSSL and the Unicode data."""
    text = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    sources = {
        "SQLCipher": "https://github.com/sqlcipher/sqlcipher",
        "OpenSSL": "https://github.com/openssl/openssl",
        "Unicode": "https://www.unicode.org/Public/18.0.0/",
    }
    entries = []
    for section in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
        title, _, rest = section.partition("\n")
        bodies = re.findall(r"^```text\n(.*?)^```", rest, re.MULTILINE | re.DOTALL)
        licence = re.search(r"\(([^()]+)\)", title)
        name = re.sub(r" \([^()]+\)", "", title)
        version = re.search(r"\d+(?:\.\d+)+", name)
        entries.append(
            Entry(
                name=" ".join(name.replace(version.group(), "").split()).replace(" :", ":")
                if version
                else name,
                version=version.group() if version else "",
                licence=licence.group(1) if licence else "see the text",
                source=next(url for word, url in sources.items() if name.startswith(word)),
                texts=tuple(("THIRD_PARTY_NOTICES.md", body) for body in bodies),
            )
        )
    return entries


def _python_text() -> tuple[tuple[str, str], ...]:
    places = (Path(sys.base_prefix), Path(sysconfig.get_path("stdlib")))
    for path in (place / "LICENSE.txt" for place in places):
        if path.is_file():
            return ((path.name, path.read_text(encoding="utf-8", errors="replace")),)
    raise SystemExit("licences: Python has no licence text here")


def _file(path: Path) -> tuple[tuple[str, str], ...]:
    return ((path.name, path.read_text(encoding="utf-8", errors="replace")),)


def other_entries(system: Iterable[str]) -> list[Entry]:
    """What no package list names: Python, the start program, fonts, icons, the sample."""
    assets = ROOT / "shell" / "pages" / "assets"
    entries = [
        Entry(
            name="Python",
            version=".".join(str(part) for part in sys.version_info[:3]),
            licence="PSF-2.0",
            source="https://www.python.org/downloads/source/",
            texts=_python_text(),
        ),
        Entry(
            name="IBM Plex",
            version="",
            licence="OFL-1.1",
            source="https://github.com/IBM/plex",
            texts=_file(assets / "fonts" / "OFL.txt"),
        ),
        Entry(
            name="Bitstream Vera fonts",
            version="",
            licence="Bitstream Vera",
            source="https://www.gnome.org/fonts/",
            texts=_file(ROOT / "src" / "clause_tracer" / "outputs" / "fonts" / "LICENSE.txt"),
        ),
        Entry(
            name="Remix Icon",
            version="4.9.1",
            licence="Remix Icon License v1.0",
            source="https://remixicon.com",
            texts=_file(ROOT / "prototype" / "LICENSE-remixicon.txt"),
            note="This app uses icons from Remix Icon (https://remixicon.com), licensed under the "
            "Remix Icon License v1.0.",
        ),
        Entry(
            name="Sample contract",
            version="",
            licence="CC BY-SA 4.0",
            source="https://creativecommons.org/licenses/by-sa/4.0/",
            texts=(),
            note="By Dominic Fallows. The sample and the practice review use changed copies of it, "
            "under the same licence.",
        ),
        *notices(),
    ]
    if sys.platform == "win32":
        entries.append(
            Entry(
                name="Microsoft WebView2 SDK",
                version="",
                licence="BSD-3-Clause",
                source="https://www.nuget.org/packages/Microsoft.Web.WebView2",
                texts=_file(TEXTS / "webview2.txt"),
                note="Inside pywebview.",
            )
        )
    if "suffixes" in system:
        entries.append(_suffix_list_entry())
    if "microsoft" in system:
        entries.append(
            Entry(
                name="Microsoft Visual C++ runtime",
                version="14",
                licence="Microsoft Distributable Code",
                source="https://learn.microsoft.com/visualstudio/releases/2022/redistribution",
                texts=(),
                note="Microsoft allows an app to carry these files.",
            )
        )
    if "bzip2" in system:
        entries.append(
            Entry(
                name="bzip2",
                version="1.0",
                licence="bzip2-1.0.6",
                source="https://sourceware.org/bzip2/",
                texts=_file(Path("/usr/share/doc/libbz2-1.0/copyright")),
            )
        )
    return entries


def check_allowed(packages: Iterable[str]) -> None:
    """Stop the build when a package in the app has a licence that ADR 0007 doesn't allow."""
    refused = [
        f"{name}: {text}"
        for name in sorted(packages)
        if not check_licences.is_allowed(name, text := check_licences.licence_text(name))
    ]
    if refused:
        raise SystemExit("licences: not allowed in the app:\n  " + "\n  ".join(refused))


def collect(paths: Iterable[str]) -> list[Entry]:
    """Every entry of the app that is built from these files, in the order of the page."""
    owners = owners_of(paths)
    if owners.unknown:
        shown = "\n  ".join(sorted(owners.unknown)[:60])
        raise SystemExit(f"licences: {len(owners.unknown)} files belong to nobody:\n  {shown}")
    # The start program of the app comes from PyInstaller, and is in no list of files.
    packages = {*owners.packages, "pyinstaller"} - {"clause-tracer"}
    check_allowed(packages)
    entries = [package_entry(name) for name in packages]
    silent = sorted(entry.name for entry in entries if not entry.texts)
    if silent:
        raise SystemExit("licences: no licence text for " + ", ".join(silent))
    entries += other_entries(owners.system)
    return sorted(entries, key=lambda entry: entry.name.lower())


def _entry_html(entry: Entry) -> str:
    def safe(text: str) -> str:
        return html.escape(text, quote=True)

    title = " · ".join(safe(part) for part in (entry.name, entry.version, entry.licence) if part)
    lines = [f"<details><summary>{title}</summary>"]
    if entry.note:
        lines.append(f'<p class="small">{safe(entry.note)}</p>')
    if entry.name == "pikepdf":
        lines.append(
            "<p class=\"small\">Clause Tracer's licence does not limit your rights to pikepdf's "
            "source code under the MPL-2.0.</p>"
        )
    is_asked = entry.name.lower() in SOURCE_ASKED
    words = "Source for this exact version" if is_asked else "Where it comes from"
    lines.append(
        f'<p class="small"><button class="link" type="button" data-act="open-source" '
        f'data-url="{safe(entry.source)}">{words}<span class="visually-hidden"> '
        "(opens in your browser)</span></button></p>"
    )
    lines += [f'<pre class="licence-text">{safe(text)}</pre>' for _name, text in entry.texts]
    return "\n".join([*lines, "</details>"])


def write_page(entries: Sequence[Entry], source: Path, target: Path) -> None:
    """Write the licences page with its list in place."""
    page = source.read_text(encoding="utf-8")
    if page.count(PLACE) != 1:
        raise SystemExit(f"licences: {source.name} has no single place for the list")
    start, rest = page.split(PLACE)
    # What stands between the place and the end of the list is for a run from the repo.
    end = rest[rest.index("</div>") :]
    listed = "\n".join(_entry_html(entry) for entry in entries)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(start + listed + "\n" + end, encoding="utf-8", newline="\n")


def write_folder(entries: Sequence[Entry], folder: Path) -> None:
    """Write each licence text as a file, so that they can be read without the app."""
    for entry in entries:
        name = re.sub(r"[^A-Za-z0-9.-]+", "-", entry.name).strip("-.")
        place = folder / name
        place.mkdir(parents=True, exist_ok=True)
        about = [entry.name, entry.version, entry.licence, entry.source, entry.note]
        texts = [("about.txt", "\n".join(line for line in about if line) + "\n"), *entry.texts]
        for number, (file, text) in enumerate(texts):
            path = place / f"{number:02}-{Path(file).name}"
            path.write_text(text, encoding="utf-8", newline="\n")


def write_parts_list(entries: Sequence[Entry], folder: Path) -> Path:
    """Write the SBOM of this system, in the CycloneDX format, with nothing in it but the app.

    It holds no date and no random number, so two equal builds give equal files. GitHub attests
    only a list with a serial number, so that number is made from the content.
    """
    version = str(importlib.metadata.version("clause-tracer"))
    system = "windows" if sys.platform == "win32" else "linux"

    def component(entry: Entry) -> dict[str, object]:
        part: dict[str, object] = {"type": "library", "name": entry.name}
        if entry.version:
            part["version"] = entry.version
        part["licenses"] = [{"license": {"name": entry.licence}}]
        if entry.is_package and entry.name != "en_core_web_md":
            name = entry.name.lower().replace("_", "-").replace(".", "-")
            part["purl"] = f"pkg:pypi/{name}@{entry.version}"
        part["externalReferences"] = [{"type": "website", "url": entry.source}]
        return part

    app = {"type": "application", "name": "Clause Tracer", "version": version}
    document = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {"component": app},
        "components": [component(entry) for entry in entries],
    }
    content = f"{system}\n{json.dumps(document)}"
    document["serialNumber"] = f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, content)}"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"clause-tracer-{version}-{system}-sbom.cdx.json"
    target.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8", newline="\n")
    return target
