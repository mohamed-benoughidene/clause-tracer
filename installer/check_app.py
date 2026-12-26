"""Check a packaged Clause Tracer from outside, as an installed program (S12C-M1-T8).

Usage: python installer/check_app.py EXE REPLIES [--window-only]
Input:   the program, and the saved replies of `make_saved_replies.py --packaged`.
Output:  one PASS or FAIL line for each check; exit code 1 when one fails.
Effects: starts the program several times, with its data in a temporary folder.
"""

import argparse
import base64
import csv
import hashlib
import html
import importlib.metadata
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import psutil

ROOT: Final = Path(__file__).resolve().parents[1]
SAMPLES: Final = ROOT / "src" / "clause_tracer" / "ingest" / "samples"
CONTRACT: Final = SAMPLES / "developer-agreement.txt"
# The labels of Spec 14.5.
EXPECTED_COUNTS: Final = {"acceptable": 4, "preferred": 1, "unsure": 3, "walk_away": 3}
RUN_SECONDS: Final = 120.0
CHILD_SECONDS: Final = 60.0
KILL_SECONDS: Final = 20.0
# Shipped whole, so that a user can replace them (MPL-2.0 and LGPL-2.1).
WHOLE_PACKAGES: Final = ("pikepdf",) if sys.platform == "win32" else ("pikepdf", "PyGObject")


@dataclass(slots=True)
class Run:
    """One run of the program: its exit code (None when it was stopped) and what it did."""

    code: int | None
    seconds: float
    listening: set[tuple[str, int]] = field(default_factory=set)
    remote: set[tuple[str, str]] = field(default_factory=set)


def _tree(pid: int) -> list[psutil.Process]:
    try:
        parent = psutil.Process(pid)
        return [parent, *parent.children(recursive=True)]
    except psutil.Error:
        return []


def _is_this_computer(address: str) -> bool:
    return address.startswith("127.") or address in ("::1", "::ffff:127.0.0.1")


def _note_connections(process: psutil.Process, run: Run) -> None:
    try:
        name = process.name()
        for one in process.net_connections(kind="inet"):
            if one.status == psutil.CONN_LISTEN:
                run.listening.add((name, one.laddr.port))
            elif one.raddr and not _is_this_computer(one.raddr.ip):
                run.remote.add((name, one.raddr.ip))
    except psutil.Error:
        return


def run_program(exe: Path, args: Sequence[str], env: dict[str, str]) -> Run:
    """Run the program to its end, and note every port and every outside address it uses."""
    start = time.monotonic()
    child = subprocess.Popen([str(exe), *args], env=env)
    run = Run(code=None, seconds=0.0)
    while child.poll() is None:
        if time.monotonic() - start > RUN_SECONDS:
            for process in reversed(_tree(child.pid)):
                process.kill()
            run.seconds = RUN_SECONDS
            return run
        for process in _tree(child.pid):
            _note_connections(process, run)
        time.sleep(0.1)
    run.code = child.returncode
    run.seconds = round(time.monotonic() - start, 1)
    return run


def _self_test_env(result_path: Path) -> dict[str, str]:
    return {
        **os.environ,
        "CT_SHELL_SELFTEST": "1",
        "CT_SHELL_SELFTEST_OUT": str(result_path),
        "CT_SHELL_SELFTEST_CONTRACT": str(CONTRACT),
        # Asks WebView2 for a debugging port. The app must drop this setting.
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": "--remote-debugging-port=9333",
    }


def _words(process: psutil.Process) -> list[str]:
    try:
        return list(process.cmdline())
    except psutil.Error:
        return []


def check_killed(exe: Path, replies: Path, folder: Path) -> list[str]:
    """Kill the window while the engine works; no part may stay. Give the problems."""
    data = folder / "killed"
    data.mkdir()
    args = [str(exe), "--saved-replies", str(replies), "--data-dir", str(data)]
    parent = subprocess.Popen(args, env=_self_test_env(folder / "killed.json"))
    deadline = time.monotonic() + CHILD_SECONDS
    engine_runs = False
    while time.monotonic() < deadline and not engine_runs:
        engine_runs = any("serve" in _words(one) for one in _tree(parent.pid)[1:])
        time.sleep(0.05)
    children = _tree(parent.pid)[1:]
    parent.kill()
    parent.wait()
    if not engine_runs:
        return ["the engine never started"]
    _gone, alive = psutil.wait_procs(children, timeout=KILL_SECONDS)
    left = [" ".join(_words(one)[:2]) for one in alive]
    for one in alive:
        one.kill()
    return [f"still running: {left}"] if left else []


def check_review(exe: Path, replies: Path, folder: Path) -> list[str]:
    """Run a whole review in the window; give the problems."""
    data = folder / "data"
    data.mkdir()
    result_path = folder / "result.json"
    env = _self_test_env(result_path)
    run = run_program(exe, ["--saved-replies", str(replies), "--data-dir", str(data)], env)
    if not result_path.exists():
        return [f"no result file; exit code {run.code} after {run.seconds} s"]
    result = json.loads(result_path.read_text(encoding="utf-8"))
    problems = []
    if result.get("ok") is not True:
        problems.append(f"the self test failed: {result.get('error')}")
    elif result.get("counts") != EXPECTED_COUNTS:
        problems.append(f"the labels are {result.get('counts')}")
    if run.code != 0:
        problems.append(f"exit code {run.code}")
    if run.listening:
        problems.append(f"open ports: {sorted(run.listening)}")
    if run.remote:
        problems.append(f"outside addresses: {sorted(run.remote)}")
    print(f"     the window ran for {run.seconds} s")
    return problems


def check_read_child(exe: Path, kind: str) -> list[str]:
    """Read one sample file in the reader part; give the problems."""
    path = CONTRACT.with_suffix(f".{kind}")
    limits = ["--memory-bytes", str(2 * 1024**3), "--page-budget-s", "20"]
    child = subprocess.run(
        [str(exe), "--read-child", *limits, f"--name={path.name}"],
        input=path.read_bytes(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=CHILD_SECONDS,
        check=False,
    )
    from clause_tracer.cli.child_reply import ChildDone, decode_child_reply

    if child.returncode != 0:
        return [f"exit code {child.returncode}"]
    reply = decode_child_reply(child.stdout)
    if not isinstance(reply, ChildDone):
        return [f"refused: {reply.code}"]
    return [] if "Brightline Studio Ltd" in reply.document.text else ["the text is not the sample"]


def check_whole(internal: Path, package: str) -> list[str]:
    """Compare the shipped files of one package with its own list; give the problems."""
    record = importlib.metadata.distribution(package).read_text("RECORD") or ""
    problems = []
    count = 0
    for name, digest, _size in csv.reader(record.splitlines()):
        is_listed = bool(digest) and not name.startswith("..") and ".dist-info" not in name
        if not is_listed or name.endswith(".pyc"):
            continue
        count += 1
        shipped = internal / name
        if not shipped.exists():
            problems.append(f"absent: {name}")
            continue
        kind, want = digest.split("=", 1)
        have = base64.urlsafe_b64encode(hashlib.new(kind, shipped.read_bytes()).digest())
        if have.rstrip(b"=").decode("ascii") != want:
            problems.append(f"changed: {name}")
    return problems if count else ["the package lists no file"]


def check_not_shipped(internal: Path) -> list[str]:
    """No GNU Readline (GPL-3.0) and no font of ReportLab, one of them GPL; give the problems."""
    found = [*internal.rglob("*readline*"), *internal.rglob("*DarkGarden*")]
    return [f"shipped: {path.name}" for path in found]


def check_licences(internal: Path) -> list[str]:
    """The licences page and folder name what is in the folder; give the problems."""
    page = (internal / "pages" / "licences.html").read_text(encoding="utf-8")
    listed = {html.unescape(title) for title in re.findall(r"<summary>([^<]+)</summary>", page)}
    names = {title.split(" · ")[0].lower().replace("_", "-") for title in listed}
    shipped = {
        re.sub(r"-[^-]+\.dist-info$", "", path.name).lower().replace("_", "-")
        for path in internal.glob("*.dist-info")
    }
    wanted = shipped | {"python", "openssl", "pyinstaller", "ibm plex", "remix icon"}
    problems = [f"not on the page: {name}" for name in sorted(wanted - names)]
    texts = [path for path in (internal / "licences").rglob("*") if path.is_file()]
    return problems if len(texts) > len(listed) else [*problems, "the licences folder is short"]


def main(argv: Sequence[str] | None = None) -> int:
    """Run every check and print its result."""
    parser = argparse.ArgumentParser(description="Check a packaged Clause Tracer.")
    parser.add_argument("exe", type=Path)
    parser.add_argument("replies", type=Path)
    parser.add_argument("--window-only", action="store_true", help="only the review in the window")
    args = parser.parse_args(argv)
    exe = args.exe.resolve()
    internal = exe.parent / "_internal"
    failed = False

    def report(name: str, problems: list[str]) -> None:
        nonlocal failed
        failed = failed or bool(problems)
        detail = f": {'; '.join(problems[:8])}" if problems else ""
        print(f"{'FAIL' if problems else 'PASS'} {name}{detail}", flush=True)

    if not args.window_only:
        for package in WHOLE_PACKAGES:
            report(f"{package} is whole", check_whole(internal, package))
        report("nothing under the GPL", check_not_shipped(internal))
        report("every licence is on the page", check_licences(internal))
        for kind in ("txt", "docx", "pdf"):
            report(f"the reader reads {kind}", check_read_child(exe, kind))
    replies = args.replies.resolve()
    # On Windows the browser part may still hold a file in the folder for a moment.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        folder = Path(name)
        report("a full review in the window", check_review(exe, replies, folder))
        if not args.window_only:
            report("nothing stays after a kill", check_killed(exe, replies, folder))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
