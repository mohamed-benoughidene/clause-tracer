"""Put the files of a release in one folder, with their checksums (S12C-M8-T4, ADR 0014, 0016).

Usage: python installer/release_files.py VERSION DOWNLOADS OUT
Input:   the folder with the three downloads that the checks passed on and the parts list of
         each system, and `uv.lock`, which names the source archive of pikepdf and its SHA-256.
Output:  OUT with those files, the source archive and `SHA256SUMS`, and beside it
         OUT.md with the words of the release.
Effects: writes OUT; downloads one file from PyPI. It publishes nothing.
"""

import argparse
import hashlib
import shutil
import tomllib
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final

ROOT: Final = Path(__file__).resolve().parents[1]
NOTES: Final = ROOT / "installer" / "release-notes.md"
FETCH_SECONDS: Final = 60


def download_names(version: str) -> tuple[str, ...]:
    """The names of the three downloads and the two parts lists."""
    return (
        f"clause-tracer-{version}-windows-setup.exe",
        f"clause-tracer_{version}_amd64.deb",
        f"clause-tracer-{version}-linux-x86_64.tar.gz",
        f"clause-tracer-{version}-windows-sbom.cdx.json",
        f"clause-tracer-{version}-linux-sbom.cdx.json",
    )


def source_of_pikepdf(lock: Path) -> tuple[str, str]:
    """The address and the SHA-256 of the source archive that `uv.lock` names."""
    packages = tomllib.loads(lock.read_text(encoding="utf-8"))["package"]
    archive = next(package["sdist"] for package in packages if package["name"] == "pikepdf")
    return archive["url"], archive["hash"].removeprefix("sha256:")


def fetch(url: str) -> bytes:
    """Download one file from PyPI."""
    if not url.startswith("https://files.pythonhosted.org/"):
        raise SystemExit(f"release: not an address of PyPI: {url}")
    with urllib.request.urlopen(url, timeout=FETCH_SECONDS) as answer:
        return bytes(answer.read())


def gather(
    version: str,
    downloads: Path,
    out: Path,
    *,
    lock: Path = ROOT / "uv.lock",
    get: Callable[[str], bytes] = fetch,
) -> None:
    """Fill the folder; stop when a file is missing, too many, or has the wrong SHA-256."""
    wanted = set(download_names(version))
    found = {path.name: path for path in downloads.rglob("clause-tracer*") if path.is_file()}
    if set(found) != wanted:
        raise SystemExit(f"release: expected {sorted(wanted)}, found {sorted(found)}")
    out.mkdir(parents=True)
    for name, path in found.items():
        shutil.copyfile(path, out / name)
    url, expected = source_of_pikepdf(lock)
    archive = get(url)
    if hashlib.sha256(archive).hexdigest() != expected:
        raise SystemExit("release: the source archive of pikepdf is not the one in uv.lock")
    (out / url.rsplit("/", 1)[-1]).write_bytes(archive)
    lines = [
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
        for path in sorted(out.iterdir())
    ]
    (out / "SHA256SUMS").write_text("".join(lines), encoding="utf-8", newline="\n")
    notes = NOTES.read_text(encoding="utf-8").replace("{version}", version)
    out.with_suffix(".md").write_text(notes, encoding="utf-8", newline="\n")


def main(argv: Sequence[str] | None = None) -> int:
    """Read the arguments and fill the folder."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    for name in ("downloads", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args(argv)
    gather(args.version, args.downloads, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
