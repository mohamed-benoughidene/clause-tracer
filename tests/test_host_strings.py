"""Only two hosts may be named in the package (testing strategy 8, S6-M6-T2).

The test reads the strings of every `.py` file outside a `tests` folder. It does not read
comments or data files. Known limit: a host written without `https://` is caught only in
lower case and with an ending listed in `HOST`; the network check at release covers the rest.
"""

import io
import re
import shutil
import tokenize
from pathlib import Path
from urllib.parse import urlsplit

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "clause_tracer"
ALLOWED_HOSTS = frozenset({"openrouter.ai", "github.com"})
# Test-set builders only: the planted line of the injected contracts holds a link that the
# app never opens, and the report looks for it (stage 10, S10-M4-T1 and S10-M4-T3).
FILE_HOSTS: dict[str, frozenset[str]] = {
    "cli/set_build.py": frozenset({"example.com"}),
    "cli/set_report.py": frozenset({"example.com"}),
    "outputs/report_mark.py": frozenset({"iptc.org", "cv.iptc.org"}),
}
XML_NAMESPACES = frozenset(
    {
        "http://schemas.openxmlformats.org/markup-compatibility/2006",
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
        "http://schemas.openxmlformats.org/package/2006/relationships",
        "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    }
)
URL = re.compile(r"[a-z][a-z0-9+.-]*://[^\s\"'<>`()]+", re.IGNORECASE)
HOST = re.compile(
    r"(?<![\w.-])(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+"
    r"(?:ai|app|cloud|co|com|dev|io|net|org|uk)(?![\w-])"
)
STRING_TOKENS = frozenset({tokenize.STRING, tokenize.FSTRING_MIDDLE})


def _hosts_in(text: str) -> list[str]:
    """Return the hosts that `text` names, other than the allowed namespace names."""
    hosts: list[str] = []
    for url in URL.findall(text):
        if url not in XML_NAMESPACES:
            hosts.append((urlsplit(url).hostname or url).lower())
    rest = URL.sub(" ", text)
    hosts.extend(host.lower() for host in HOST.findall(rest))
    return hosts


def host_problems(package: Path) -> list[str]:
    """Return `path:line: host` for each host outside ALLOWED_HOSTS in the package's code."""
    problems: list[str] = []
    for path in sorted(package.rglob("*.py")):
        relative = path.relative_to(package)
        if "tests" in relative.parts:
            continue
        allowed = ALLOWED_HOSTS | FILE_HOSTS.get(relative.as_posix(), frozenset())
        source = io.StringIO(path.read_text(encoding="utf-8"))
        for token in tokenize.generate_tokens(source.readline):
            if token.type not in STRING_TOKENS:
                continue
            for host in _hosts_in(token.string):
                if host not in allowed:
                    problems.append(f"{relative.as_posix()}:{token.start[0]}: {host}")
    return problems


def test_the_package_names_only_the_allowed_hosts() -> None:
    assert host_problems(PACKAGE) == []


def test_planted_hosts_are_found(tmp_path: Path) -> None:
    package = tmp_path / "clause_tracer"
    shutil.copytree(PACKAGE, package, ignore=shutil.ignore_patterns("__pycache__"))
    planted = "\n".join(
        (
            'A = "https://telemetry.example.com/v1"',
            'B = f"api.example.io/{A}"',
            'C = "https://openrouter.ai/api/v1"',
            'D = "https://github.com/owner/clause-tracer/releases"',
            'E = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"',
            'F = "http://schemas.openxmlformats.org/drawingml/2006/main"',
            "# https://comment.example.com is not a string",
            "",
        )
    )
    (package / "cli" / "_planted.py").write_text(planted, encoding="utf-8")
    (package / "cli" / "tests" / "planted.py").write_text(
        'A = "https://telemetry.example.com"\n', encoding="utf-8"
    )

    assert host_problems(package) == [
        "cli/_planted.py:1: telemetry.example.com",
        "cli/_planted.py:2: api.example.io",
        "cli/_planted.py:6: schemas.openxmlformats.org",
    ]


def test_a_file_without_an_allowance_cannot_name_example_com(tmp_path: Path) -> None:
    package = tmp_path / "clause_tracer"
    shutil.copytree(PACKAGE, package, ignore=shutil.ignore_patterns("__pycache__"))
    (package / "cli" / "_planted.py").write_text('A = "http://example.com/x"\n', encoding="utf-8")

    assert host_problems(package) == ["cli/_planted.py:1: example.com"]
