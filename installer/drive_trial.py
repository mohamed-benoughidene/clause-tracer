"""Trial: list and click the controls of the installed app through the accessibility tree."""

import os
import subprocess
import sys
import time
from pathlib import Path

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi  # noqa: E402

exe, replies, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])


def run(*words: str) -> str:
    return subprocess.run(words, capture_output=True, text=True, check=False).stdout


def shot(name: str) -> None:
    run("import", "-window", "root", str(out / f"{name}.png"))


def walk(node, depth=0):
    if node is None or depth > 40:
        return
    yield node, depth
    for index in range(node.get_child_count()):
        try:
            yield from walk(node.get_child_at_index(index), depth + 1)
        except Exception as error:  # noqa: BLE001
            print("child error", error)


def our_app():
    desktop = Atspi.get_desktop(0)
    names = []
    for index in range(desktop.get_child_count()):
        app = desktop.get_child_at_index(index)
        names.append(app.get_name())
        if "lause" in (app.get_name() or ""):
            return app
    print("apps:", names)
    return None


def dump(name: str) -> list:
    rows = []
    app = our_app()
    for node, depth in walk(app):
        box = None
        try:
            box = node.get_extents(Atspi.CoordType.SCREEN)
        except Exception:  # noqa: BLE001
            pass
        place = (box.x, box.y, box.width, box.height) if box else None
        showing = node.get_state_set().contains(Atspi.StateType.SHOWING)
        rows.append((node.get_role_name(), node.get_name(), place, showing))
        (out / f"{name}.txt").open("a").write(f"{'  ' * depth}{rows[-1]}\n")
    print(name, len(rows), "nodes")
    return rows


def click(name: str, rows: list) -> bool:
    for role, label, place, showing in rows:
        if label and name in label and showing and place and place[2] > 0:
            x, y = place[0] + place[2] // 2, place[1] + place[3] // 2
            print("click", role, repr(label), x, y)
            run("xdotool", "mousemove", str(x), str(y), "click", "1")
            return True
    print("NOT FOUND", name)
    return False


Atspi.init()
run("gsettings", "set", "org.gnome.desktop.interface", "toolkit-accessibility", "true")
env = {**os.environ, "GNOME_ACCESSIBILITY": "1", "NO_AT_BRIDGE": "0"}
data = out / "data"
data.mkdir(parents=True)
log = (out / "app.log").open("w")
app = subprocess.Popen(
    [exe, "--saved-replies", replies, "--data-dir", str(data.resolve())],
    env=env, stdout=log, stderr=log,
)
for turn in range(8):
    time.sleep(4)
    shot(f"start-{turn}")
    rows = dump(f"start-{turn}")
    if len(rows) > 30:
        break
print(run("xdotool", "search", "--name", "Clause"))
for step in ("New review", "Load file", "Choose"):
    click(step, rows)
    time.sleep(3)
    shot(step.replace(" ", "-"))
    rows = dump(step.replace(" ", "-"))
app.terminate()
