"""Check the Windows installer from outside (S12C-M3-T2). Windows only, for a test computer.

Usage: python installer/check_setup.py SETUP REPLIES
       python installer/check_setup.py SETUP --refused-by-old-windows
Input:   the installer, and the saved replies of `make_saved_replies.py --packaged`.
Output:  one PASS or FAIL line for each check; exit code 1 when one fails.
Effects: installs and removes the app, and changes registry values that it puts back.
         It needs an administrator, so it runs only on GitHub's test computers.
"""

import argparse
import contextlib
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Final

if sys.platform != "win32":
    raise SystemExit("this check runs on Windows only")

import winreg

INSTALLER: Final = Path(__file__).resolve().parent
APP_FOLDER: Final = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Clause Tracer"
EXE: Final = APP_FOLDER / "clause-tracer.exe"
SILENT: Final = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")
WEBVIEW2: Final = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
WEBVIEW2_PLACES: Final = (
    (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\{WEBVIEW2}"),
    (winreg.HKEY_CURRENT_USER, rf"Software\{WEBVIEW2}"),
)
POLICY: Final = r"Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments"
SETUP_SECONDS: Final = 300.0
WINDOW_SECONDS: Final = 60.0


def run_setup(setup: Path, log: Path) -> int:
    """Run the installer with nobody present; give its exit code."""
    command = [str(setup), *SILENT, f"/LOG={log}"]
    return subprocess.run(command, timeout=SETUP_SECONDS, check=False).returncode


def check_refusal(setup: Path, folder: Path, words: str) -> list[str]:
    """The installer refuses, says why in its log and installs nothing; give the problems."""
    log = folder / "refused.log"
    code = run_setup(setup, log)
    problems = [] if code != 0 else ["the installer did not refuse"]
    if words not in log.read_text(encoding="utf-8", errors="replace"):
        problems.append(f"the log does not say: {words}")
    if EXE.exists():
        problems.append("the app was installed")
    return problems


@contextlib.contextmanager
def without_webview2() -> Iterator[None]:
    """Take away the two version values that show WebView2, then put them back."""
    kept = []
    access = winreg.KEY_READ | winreg.KEY_WRITE
    for root, path in WEBVIEW2_PLACES:
        with (
            contextlib.suppress(FileNotFoundError),
            winreg.OpenKey(root, path, access=access) as key,
        ):
            value, _kind = winreg.QueryValueEx(key, "pv")
            winreg.DeleteValue(key, "pv")
            kept.append((root, path, value))
    try:
        yield
    finally:
        for root, path, value in kept:
            with winreg.OpenKey(root, path, access=access) as key:
                winreg.SetValueEx(key, "pv", 0, winreg.REG_SZ, value)


@contextlib.contextmanager
def port_from_the_registry() -> Iterator[None]:
    """Ask WebView2 for a debugging port through the registry, then take it away."""
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, POLICY) as key:
        winreg.SetValueEx(key, EXE.name, 0, winreg.REG_SZ, "--remote-debugging-port=9333")
    try:
        yield
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, POLICY)


def check_app(replies: Path, *more: str) -> list[str]:
    """Run the app's own check; give the problems."""
    command = [sys.executable, str(INSTALLER / "check_app.py"), str(EXE), str(replies), *more]
    code = subprocess.run(command, check=False).returncode
    return [] if code == 0 else ["see the lines above"]


def _uninstall() -> int:
    command = [str(APP_FOLDER / "unins000.exe"), *SILENT]
    return subprocess.run(command, timeout=SETUP_SECONDS, check=False).returncode


def check_uninstall_waits_for_the_app(replies: Path, folder: Path) -> list[str]:
    """With the app open, the uninstaller must stop and leave the app whole."""
    data = folder / "open"
    data.mkdir()
    app = subprocess.Popen([str(EXE), "--saved-replies", str(replies), "--data-dir", str(data)])
    time.sleep(5)
    try:
        if app.poll() is not None:
            return ["the app did not stay open"]
        code = _uninstall()
        problems = [] if code != 0 else ["the uninstaller did not stop"]
        return problems if EXE.exists() else [*problems, "the app is gone"]
    finally:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(app.pid)], check=False)
        app.wait(WINDOW_SECONDS)


def check_uninstall() -> list[str]:
    """The uninstaller removes the whole folder; give the problems."""
    code = _uninstall()
    # The uninstaller starts a copy of itself and ends, so its last file goes a moment later.
    deadline = time.monotonic() + WINDOW_SECONDS
    while APP_FOLDER.exists() and time.monotonic() < deadline:
        time.sleep(0.5)
    problems = [] if code == 0 else [f"exit code {code}"]
    return [*problems, "the folder is still there"] if APP_FOLDER.exists() else problems


def main(argv: Sequence[str] | None = None) -> int:
    """Run every check and print its result."""
    parser = argparse.ArgumentParser(description="Check the Windows installer.")
    parser.add_argument("setup", type=Path)
    parser.add_argument("replies", type=Path, nargs="?")
    parser.add_argument("--refused-by-old-windows", action="store_true")
    args = parser.parse_args(argv)
    setup = args.setup.resolve()
    failed = False

    def report(name: str, check: Callable[[], list[str]]) -> None:
        nonlocal failed
        try:
            problems = check()
        except Exception as error:
            problems = [f"{type(error).__name__}: {error}"]
        failed = failed or bool(problems)
        detail = f": {'; '.join(problems)}" if problems else ""
        print(f"{'FAIL' if problems else 'PASS'} {name}{detail}", flush=True)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        folder = Path(name)
        if args.refused_by_old_windows:
            words = "Refused: older than Windows 11."
            report("old Windows is refused", lambda: check_refusal(setup, folder, words))
            return 1 if failed else 0
        if args.replies is None:
            parser.error("give the saved replies")
        replies = args.replies.resolve()
        with without_webview2():
            words = "Refused: no WebView2."
            report("no WebView2 is refused", lambda: check_refusal(setup, folder, words))

        def install() -> list[str]:
            code = run_setup(setup, folder / "setup.log")
            return [] if code == 0 and EXE.exists() else [f"exit code {code}"]

        report("the app installs", install)
        report("the installed app works", lambda: check_app(replies))
        with port_from_the_registry():
            report(
                "no port opens through the registry", lambda: check_app(replies, "--window-only")
            )
        report(
            "the uninstaller waits for the app",
            lambda: check_uninstall_waits_for_the_app(replies, folder),
        )
        report("the app uninstalls", check_uninstall)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
