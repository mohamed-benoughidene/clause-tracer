"""Make the two Linux downloads from the packaged folder (S12C-M2-T1, ADR 0009).

Usage: python installer/build_linux.py VERSION
Input:   `dist/clause-tracer/` and `dropped.json`, both made by PyInstaller, and
         `SOURCE_DATE_EPOCH` in the environment.
Output:  `dist/clause-tracer_VERSION_amd64.deb` and
         `dist/clause-tracer-VERSION-linux-x86_64.tar.gz`.
         Equal input gives equal files.
Raises:  SystemExit with a reason when the libraries no longer match `DEPENDS`.
Effects: writes the two files and the work folder `build/deb/`. Runs only on Ubuntu 24.04.
"""

import gzip
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from collections.abc import Iterable
from pathlib import Path
from typing import Final

ROOT: Final = Path(__file__).resolve().parents[1]
APP: Final = ROOT / "dist" / "clause-tracer"
# The packages of Ubuntu 24.04 that hold what the app takes from the system. The program
# works the list out again at each build and stops when it differs.
DEPENDS: Final = (
    "gir1.2-gtk-3.0",
    "gir1.2-webkit2-4.1",
    "libc6 (>= 2.38)",
    "libcairo-gobject2",
    "libcairo2",
    "libffi8",
    "libgcc-s1",
    "libgirepository-1.0-1",
    "libglib2.0-0t64",
    "liblzma5",
    "libsqlite3-0",
    "libssl3t64",
    "libstdc++6",
    "libuuid1",
    "libwebkit2gtk-4.1-0",
    "zlib1g",
)
# Loaded by name while the app runs, so no file asks for them.
LOADED_BY_NAME: Final = frozenset({"gir1.2-gtk-3.0", "gir1.2-webkit2-4.1", "libwebkit2gtk-4.1-0"})
CONTROL: Final = """\
Package: clause-tracer
Version: {version}
Section: text
Priority: optional
Architecture: amd64
Maintainer: Clause Tracer <91436391+mohamed-benoughidene@users.noreply.github.com>
Installed-Size: {size}
Depends: {depends}
Homepage: https://github.com/mohamed-benoughidene/clause-tracer
Description: check a contract against your own playbook
 Clause Tracer reads a contract on this computer, labels each position of the
 user's own playbook and shows the exact words each label rests on.
"""


def package_of(listing: str) -> str | None:
    """The 64-bit package in the output of `dpkg -S`, or None; diversion lines are not packages."""
    names = sorted(
        line.split(":")[0]
        for line in listing.splitlines()
        if ":" in line and not line.startswith("diversion ")
    )
    wanted = [name for name in names if not name.startswith("lib32") and "-i386" not in name]
    return wanted[0] if wanted else None


def newest_glibc(texts: Iterable[str]) -> str:
    """The newest GLIBC version that the `objdump -p` texts ask for."""
    found = {
        (int(major), int(minor))
        for text in texts
        for major, minor in re.findall(r"GLIBC_(\d+)\.(\d+)", text)
    }
    major, minor = max(found)
    return f"{major}.{minor}"


def _read(command: list[str]) -> str:
    return subprocess.run(command, capture_output=True, text=True, check=False).stdout


def needed_packages(app: Path) -> tuple[str, ...]:
    """The packages that hold the libraries that the shipped files ask for."""
    files = [app / "clause-tracer", *sorted(app.rglob("*.so*"))]
    shipped = {path.name for path in files}
    texts = [_read(["objdump", "-p", str(path)]) for path in files]
    libraries = {name for text in texts for name in re.findall(r"NEEDED\s+(\S+)", text)}
    packages = {package_of(_read(["dpkg", "-S", f"*/{name}"])) for name in libraries - shipped}
    named = {name for name in packages if name is not None} | LOADED_BY_NAME
    named.discard("libc6")
    return tuple(sorted({*named, f"libc6 (>= {newest_glibc(texts)})"}))


def _settle(folder: Path, epoch: int) -> None:
    """Give every file the same owner bits and the same time in every build."""
    for path in sorted(folder.rglob("*"), reverse=True):
        if not path.is_symlink():
            is_program = path.is_dir() or path.stat().st_mode & 0o100
            path.chmod(0o755 if is_program else 0o644)
        os.utime(path, (epoch, epoch), follow_symlinks=False)
    # The package holds the top folder too, and its permissions follow the umask of the computer.
    folder.chmod(0o755)
    os.utime(folder, (epoch, epoch))


def build_deb(version: str, epoch: int) -> Path:
    """Build the Debian package."""
    root = ROOT / "build" / "deb"
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(APP, root / "opt" / "clause-tracer", symlinks=True)
    placed = {
        "usr/share/applications/clause-tracer.desktop": ROOT / "installer/clause-tracer.desktop",
        "usr/share/icons/hicolor/256x256/apps/clause-tracer.png": ROOT
        / "assets/clause-tracer-symbol.png",
        "usr/share/icons/hicolor/scalable/apps/clause-tracer.svg": ROOT
        / "assets/clause-tracer-symbol.svg",
        "usr/share/doc/clause-tracer/copyright": ROOT / "LICENSE",
    }
    for name, source in placed.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, root / name)
    size = sum(path.stat().st_size for path in root.rglob("*") if path.is_file()) // 1024
    (root / "DEBIAN").mkdir()
    control = CONTROL.format(version=version, size=size, depends=", ".join(DEPENDS))
    (root / "DEBIAN" / "control").write_text(control, encoding="utf-8")
    _settle(root, epoch)
    target = ROOT / "dist" / f"clause-tracer_{version}_amd64.deb"
    subprocess.run(
        ["dpkg-deb", "--build", "--root-owner-group", "-Zxz", str(root), str(target)], check=True
    )
    return target


def build_archive(version: str, epoch: int) -> Path:
    """Build the archive for the other Linux systems: one folder, `clause-tracer/`."""

    def plain(entry: tarfile.TarInfo) -> tarfile.TarInfo:
        entry.uid = entry.gid = 0
        entry.uname = entry.gname = "root"
        entry.mtime = epoch
        return entry

    target = ROOT / "dist" / f"clause-tracer-{version}-linux-x86_64.tar.gz"
    source = ROOT / "build" / "deb" / "opt" / "clause-tracer"
    with (
        target.open("wb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=epoch) as packed,
        tarfile.open(fileobj=packed, mode="w", format=tarfile.GNU_FORMAT) as archive,
    ):
        archive.add(source, "clause-tracer", filter=plain)
        licence = (ROOT / "LICENSE").read_bytes()
        entry = tarfile.TarInfo("clause-tracer/LICENSE")
        entry.size = len(licence)
        archive.addfile(plain(entry), io.BytesIO(licence))
    return target


def main() -> int:
    """Check the libraries, then build both files."""
    if len(sys.argv) != 2:
        raise SystemExit("usage: build_linux.py VERSION")
    version, epoch = sys.argv[1], int(os.environ["SOURCE_DATE_EPOCH"])
    found = needed_packages(APP)
    if found != DEPENDS:
        lost, new = sorted(set(DEPENDS) - set(found)), sorted(set(found) - set(DEPENDS))
        raise SystemExit(f"DEPENDS must change: no longer needed {lost}, new {new}")
    print(len(json.loads((ROOT / "dropped.json").read_text(encoding="utf-8"))), "files left out")
    for path in (build_deb(version, epoch), build_archive(version, epoch)):
        print(path.name, path.stat().st_size // 1_000_000, "MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
