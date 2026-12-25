# The build recipe of the installed app, for Linux and Windows (S12C-M1-T8, ADR 0009).
# Run from the repo root: pyinstaller --noconfirm installer/clause-tracer.spec
# It makes one folder, dist/clause-tracer/. On Linux, GTK, WebKit and every other library
# that belongs to the system stay out; dropped.json beside dist/ lists them for the package.
import json
import os
import sys

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules, copy_metadata

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
IS_WINDOWS = sys.platform == "win32"

# Shipped with every file they have. pikepdf (MPL-2.0) and PyGObject (LGPL-2.1) must also
# stay replaceable, so their Python files lie on disk as plain files.
WHOLE = ["pikepdf"] if IS_WINDOWS else ["pikepdf", "gi", "pygtkcompat"]
COLLECTED = ["spacy", "thinc", "en_core_web_md", "srsly", "cymem", "preshed", "murmurhash", "blis",
             "presidio_analyzer", "phonenumbers", "tldextract", "lingua", "nupunkt", "sqlcipher3",
             "spacy_legacy", "spacy_loggers", "keyring", "reportlab"]
METADATA = ["spacy", "thinc", "spacy-legacy", "spacy-loggers", "en-core-web-md", "presidio-analyzer",
            "keyring", "pikepdf", "srsly", "catalogue"]
# `readline` would bring GNU Readline (GPL-3.0) into the folder, and the app never uses it.
NOT_SHIPPED = ["readline", "pytest", "_pytest", "hypothesis", "playwright", "faker", "mypy", "tkinter",
               "torch", "webview.platforms.qt", "webview.platforms.cef", "PyQt5", "PyQt6", "PySide6"]


def is_not_a_test(name):
    return ".tests" not in name


datas = [(os.path.join(ROOT, "shell", "pages"), "pages")]
datas += collect_data_files("clause_tracer", excludes=["**/tests/**", "**/samples/**", "**/*.md"])
hidden = collect_submodules("clause_tracer", filter=is_not_a_test)
hidden += collect_submodules("clause_tracer_shell", filter=is_not_a_test)
hidden += ["webview.platforms.winforms" if IS_WINDOWS else "webview.platforms.gtk"]
binaries = []
for name in COLLECTED:
    found = collect_all(name, filter_submodules=is_not_a_test)
    datas += found[0]
    binaries += found[1]
    hidden += found[2]
for name in WHOLE:
    datas += collect_data_files(name, include_py_files=True)
    hidden += collect_submodules(name, filter=is_not_a_test)
for name in METADATA:
    datas += copy_metadata(name)

a = Analysis(
    [os.path.join(SPECPATH, "entry.py")],
    pathex=[os.path.join(ROOT, "src"), os.path.join(ROOT, "shell")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=NOT_SHIPPED,
    module_collection_mode={name: "py" for name in WHOLE},
)

if not IS_WINDOWS:
    SYSTEM = ("/usr/lib/", "/lib/")
    HOST_DATA = ("gi_typelibs", "share/", "lib/gdk-pixbuf", "gio_modules", "etc/")
    # Fedora names this library libbz2.so.1, so Python's bz2 module would not load there.
    SHIPPED_ANYWAY = ("libbz2.so.1.0",)
    dropped = sorted({(os.path.basename(entry[0]), entry[1]) for entry in a.binaries
                      if entry[1] and os.path.realpath(entry[1]).startswith(SYSTEM)
                      and os.path.basename(entry[0]) not in SHIPPED_ANYWAY})
    with open(os.path.join(DISTPATH, "..", "dropped.json"), "w", encoding="utf-8") as handle:
        json.dump(dropped, handle, indent=1)
    names = {name for name, _ in dropped}
    a.binaries = [entry for entry in a.binaries
                  if os.path.basename(entry[0]) not in names and not entry[0].startswith(HOST_DATA)]
    a.datas = [entry for entry in a.datas if not entry[0].startswith(HOST_DATA)]
    # numpy's own folder and the top folder each get numpy's big library: keep numpy's.
    kept = {os.path.basename(entry[0]) for entry in a.binaries if ".libs/" in entry[0]}
    a.binaries = [entry for entry in a.binaries if "/" in entry[0] or entry[0] not in kept]

pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="clause-tracer", debug=False,
          strip=False, upx=False, console=False,
          icon=os.path.join(ROOT, "assets", "clause-tracer-symbol.png") if IS_WINDOWS else None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="clause-tracer")
