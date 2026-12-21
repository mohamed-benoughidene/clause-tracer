#!/usr/bin/env python3
"""Copy the prototype's shared look into the shell pages, and check the copies.

Run it with ``.venv/bin/uv run python scripts/sync_shell_assets.py`` after a
change to the prototype, and with ``--check`` to see whether the copies are
current. The prototype stays the source of the look; the shell never edits
the copies. Standard library only.
"""

from __future__ import annotations

import argparse
import filecmp
from collections.abc import Sequence
from pathlib import Path
from typing import Final

ROOT: Final[Path] = Path(__file__).resolve().parent.parent
SOURCE_DIR: Final[Path] = ROOT / "prototype"
TARGET_DIR: Final[Path] = ROOT / "shell" / "pages" / "assets"

# The shared files of the prototype look, copied as they are.
ASSET_NAMES: Final[tuple[str, ...]] = (
    "styles.css",
    "icons.js",
    "app.js",
    "logo.svg",
    "logo-dark.svg",
    "symbol.svg",
    "symbol-dark.svg",
    "hero-butterflies.webp",
    *(
        f"fonts/{name}"
        for name in (
            "IBMPlexMono-Regular.woff2",
            "IBMPlexMono-Medium.woff2",
            "IBMPlexSans-Regular.woff2",
            "IBMPlexSans-Italic.woff2",
            "IBMPlexSans-Medium.woff2",
            "IBMPlexSans-SemiBold.woff2",
            "IBMPlexSans-Bold.woff2",
            "IBMPlexSerif-Regular.woff2",
            "IBMPlexSerif-Italic.woff2",
            "IBMPlexSerif-SemiBold.woff2",
            "IBMPlexSerif-Bold.woff2",
            "OFL.txt",
        )
    ),
)


def sync(source: Path, target: Path) -> None:
    """Copy every asset from `source` to `target`, making `target` first."""
    target.mkdir(parents=True, exist_ok=True)
    for name in ASSET_NAMES:
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        (target / name).write_bytes((source / name).read_bytes())


def check(source: Path, target: Path) -> list[str]:
    """The asset names whose copy is missing or differs from its source."""
    return [
        name
        for name in ASSET_NAMES
        if not (target / name).is_file()
        or not filecmp.cmp(source / name, target / name, shallow=False)
    ]


def main(argv: Sequence[str] | None = None) -> int:
    """Sync the copies, or with `--check` print the stale ones and return 1."""
    parser = argparse.ArgumentParser(description="Copy the prototype look into the shell pages.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="print the copies that differ from the prototype; change nothing",
    )
    args = parser.parse_args(argv)
    if args.check:
        stale = check(SOURCE_DIR, TARGET_DIR)
        for name in stale:
            print(name)
        return 1 if stale else 0
    sync(SOURCE_DIR, TARGET_DIR)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
