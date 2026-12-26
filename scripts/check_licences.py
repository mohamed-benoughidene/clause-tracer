"""The licence check: the runtime group must be MIT, BSD or Apache.

A named package may use another licence when its text equals the stated
one, so a changed licence fails. In any other text one choice of an `OR`
is enough, and every piece of an `AND` or of a list must be allowed. A
package that declares no licence may be named with the SHA-256 of its
licence file. See ADR 0007 action item 2 and its amendments, and
docs/testing-strategy.md section 8.
"""

import hashlib
import importlib.metadata
import re
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from packaging.requirements import Requirement

ALLOWED: Final[frozenset[str]] = frozenset(
    {
        "MIT",
        "MIT License",
        "MIT-0",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "BSD License",
        "BSD",
        "Apache-2.0",
        "Apache Software License",
        "Apache 2.0",
        "ISC",
        "ISC License",
        "0BSD",
        "Zlib",
        "CC0-1.0",
        "CNRI-Python",
    }
)

NAMED_EXCEPTIONS: Final[Mapping[str, str]] = {
    "pikepdf": "MPL-2.0",
    "pillow": "MIT-CMU",
    "typing-extensions": "PSF-2.0",
    "pypdfium2": "BSD-3-Clause, Apache-2.0, dependency licenses",
    "sqlcipher3": "Zlib",
    "clr-loader": "MIT",
    "certifi": "MPL-2.0",
    "tqdm": "MPL-2.0 AND MIT",
    # Only in the installed app (`installer/licences.py` checks them): the Linux window, and
    # PyInstaller, whose exception allows its start program in an app under any licence.
    "pygobject": "GNU Lesser General Public License v2.1 (LGPLv2.1)",
    "pycairo": "LGPL-2.1-only OR MPL-1.1",
    "pyinstaller": (
        "GPLv2-or-later with a special exception which allows to use PyInstaller to build and "
        "distribute non-free programs (including commercial ones)"
    ),
    # Its small start scripts, which can be in the app, are Apache-2.0. The rest stays outside.
    "pyinstaller-hooks-contrib": ("Apache Software License, GNU General Public License v2 (GPLv2)"),
    "reportlab": (
        "BSD license (see license.txt for details), Copyright (c) 2000-2025, ReportLab Inc."
    ),
}

# SHA-256 of the package's LICENSE file, line endings normalised to LF (the
# zlib licence; read from the 0.6.5 wheel, 3 Dec 2026).
LICENCE_FILE_SHA256: Final[Mapping[str, str]] = {
    "sqlcipher3": "fa23cf250126548e90008fe92de4ee76d485bfbb3592f5be8aa731775892a960",
    # The MIT licence file of the 0.3.1 wheel (Windows only, a pywebview dependency;
    # its metadata names no licence; read from the wheel of uv.lock, 20 Dec 2026).
    "clr-loader": "dd6bdca10cdc3b24c6b0b6cef5fd611b7feb6917f127833283ddcdb310d3b453",
}

_LIST_PATTERN: Final[re.Pattern[str]] = re.compile(r"[,;]")


def _normalise(name: str) -> str:
    """Return the name in the form the exceptions and the output use."""
    return name.lower().replace("_", "-")


def _applies(requirement: Requirement, extras: frozenset[str]) -> bool:
    """True when the requirement applies on this system.

    `extras` holds the extras that the parent requirement asked for.
    """
    marker = requirement.marker
    if marker is None:
        return True
    return any(marker.evaluate({"extra": extra}) for extra in ("", *extras))


def runtime_packages(pyproject: Path) -> tuple[str, ...]:
    """Return the installed runtime packages, with their dependencies, sorted."""
    with pyproject.open("rb") as handle:
        document = tomllib.load(handle)
    project = document["project"]
    groups = document.get("dependency-groups", {})
    direct = [Requirement(text) for text in project["dependencies"]]
    direct += [Requirement(text) for text in groups.get("shell", [])]
    pending = [requirement for requirement in direct if _applies(requirement, frozenset())]
    walked: set[tuple[str, frozenset[str]]] = set()
    while pending:
        requirement = pending.pop()
        extras = frozenset(requirement.extras)
        key = (_normalise(requirement.name), extras)
        if key in walked:
            continue
        walked.add(key)
        try:
            distribution = importlib.metadata.distribution(requirement.name)
        except importlib.metadata.PackageNotFoundError:
            raise SystemExit(f"licences: {requirement.name} is not installed") from None
        for text in distribution.requires or ():
            child = Requirement(text)
            if _applies(child, extras):
                pending.append(child)
    return tuple(sorted({name for name, _extras in walked}))


def licence_text(name: str) -> str:
    """Return the licence the installed package declares."""
    metadata = importlib.metadata.distribution(name).metadata
    expression = metadata.get("License-Expression")
    if expression:
        return expression
    declared = metadata.get("License")
    if declared and len(declared) <= 200:
        return declared
    prefix = "License :: OSI Approved :: "
    classifiers = [
        value.removeprefix(prefix)
        for value in metadata.get_all("Classifier") or ()
        if value.startswith("License ::")
    ]
    if classifiers:
        return ", ".join(classifiers)
    if name in LICENCE_FILE_SHA256 and _licence_file_matches(name):
        return NAMED_EXCEPTIONS[name]
    return "unknown"


def _licence_file_matches(name: str) -> bool:
    """True when the package's licence file has the stated SHA-256."""
    distribution = importlib.metadata.distribution(name)
    for value in distribution.metadata.get_all("License-File") or ():
        text = distribution.read_text(f"licenses/{value}")
        if text is not None:
            normalised = text.replace("\r\n", "\n").encode("utf-8")
            if hashlib.sha256(normalised).hexdigest() == LICENCE_FILE_SHA256[name]:
                return True
    return False


def is_allowed(name: str, text: str) -> bool:
    """True when the package may ship with the app."""
    stated = NAMED_EXCEPTIONS.get(name)
    if stated is not None:
        return text == stated
    if "(" in text or ")" in text:
        return False
    return all(_part_is_allowed(part) for part in _LIST_PATTERN.split(text))


def _part_is_allowed(part: str) -> bool:
    """True when at least one `OR` choice has only allowed `AND` pieces."""
    return any(
        all(piece.strip() in ALLOWED for piece in choice.split(" AND "))
        for choice in part.split(" OR ")
    )


def main() -> int:
    """Check every runtime package and return the exit code."""
    pyproject = Path(__file__).resolve().parent.parent / "pyproject.toml"
    names = runtime_packages(pyproject)
    offenders = 0
    for name in names:
        text = licence_text(name)
        if not is_allowed(name, text):
            print(f"{name} {text}")
            offenders += 1
    if offenders:
        return 1
    print(f"licences: ok ({len(names)} packages)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
