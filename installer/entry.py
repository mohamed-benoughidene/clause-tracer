"""The one program of the installed app (S12C-M1-T7).

Input:   the command line. `--read-child ...` reads one contract file, `serve ...` runs the
         engine, `delete-everything --yes` deletes the data for the uninstaller, and
         anything else opens the window.
Output:  the exit code of that part.
Effects: cleans the environment first, then runs the part.

PyInstaller freezes this file. It is the only file that knows both packages: the window
starts the engine as a child process, and in the installed app that child is this program.
"""

import os
import sys
from collections.abc import MutableMapping, Sequence
from typing import Final

ENGINE_WORDS: Final = ("--read-child", "serve")
ERASE_WORD: Final = "delete-everything"
# The installer looks for this name, to ask the user to close the app first.
MUTEX_NAME: Final = "ClauseTracerIsRunning"
WEBVIEW2_PREFIX: Final = "WEBVIEW2_"
# PyInstaller's hooks point these at the bundle, but GTK, WebKit and GStreamer come from the system.
GTK_VARIABLES: Final = (
    "GI_TYPELIB_PATH",
    "GIO_MODULE_DIR",
    "GDK_PIXBUF_MODULE_FILE",
    "GTK_PATH",
    "GTK_DATA_PREFIX",
    "GTK_EXE_PREFIX",
    "PANGO_LIBDIR",
    "PANGO_SYSCONFDIR",
    "GST_PLUGIN_PATH",
    "GST_PLUGIN_SYSTEM_PATH",
    "GST_REGISTRY",
    "GST_REGISTRY_FORK",
)
SYSTEM_DATA_FOLDERS: Final = ("/usr/local/share", "/usr/share")


def drop_webview2_settings(env: MutableMapping[str, str]) -> None:
    """Remove every WebView2 setting: one of them can open a debugging port."""
    for name in [name for name in env if name.upper().startswith(WEBVIEW2_PREFIX)]:
        del env[name]


def use_system_gtk(env: MutableMapping[str, str], bundle: str) -> None:
    """Undo what PyInstaller did to the environment, so GTK comes from the system."""
    for name in GTK_VARIABLES:
        env.pop(name, None)
    folders = env.get("XDG_DATA_DIRS", "").split(":")
    kept = [folder for folder in folders if folder and not folder.startswith(bundle)]
    env["XDG_DATA_DIRS"] = ":".join(kept or SYSTEM_DATA_FOLDERS)
    original = env.pop("LD_LIBRARY_PATH_ORIG", "")
    if original:
        env["LD_LIBRARY_PATH"] = original
    else:
        env.pop("LD_LIBRARY_PATH", None)


def fill_missing_streams() -> None:
    """Give a program with no console a place to write: there, both streams are None."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115


def hold_mutex() -> None:
    """Tell the Windows installer that the app runs; the name goes when the program ends."""
    if sys.platform == "win32":
        import ctypes

        ctypes.WinDLL("kernel32").CreateMutexW(None, False, MUTEX_NAME)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the part that the command line asks for."""
    given = list(sys.argv[1:] if argv is None else argv)
    is_engine = bool(given) and given[0] in ENGINE_WORDS
    if is_engine:
        from clause_tracer.cli.__main__ import main as engine_main

        return engine_main(given)
    fill_missing_streams()
    if given and given[0] == ERASE_WORD:
        from clause_tracer.cli.erase_command import main as erase_main

        return erase_main(given)
    from clause_tracer_shell.app import main as window_main

    return window_main(given)


def prepare() -> None:
    """Clean the environment of this process, before any other import."""
    drop_webview2_settings(os.environ)
    hold_mutex()
    bundle = getattr(sys, "_MEIPASS", None)
    if isinstance(bundle, str) and sys.platform.startswith("linux"):
        use_system_gtk(os.environ, bundle)


if __name__ == "__main__":
    prepare()
    code = main()
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:
            stream.flush()
    # pywebview can leave a helper thread that waits on a window that is gone.
    os._exit(code)
