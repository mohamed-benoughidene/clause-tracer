# installer

Turns the repo into the installed app and checks the result (ADR 0009, ADR 0014). Nothing here is part of the app itself, except `entry.py`.

| File | Input | Output |
| --- | --- | --- |
| `entry.py` | the command line of the installed app | the one program: `--read-child` and `serve` run the engine package, `delete-everything --yes` deletes the data of this user for the uninstaller, and anything else opens the window. It cleans the environment first: the system's own GTK on Linux, and no WebView2 setting from outside on Windows |
| `clause-tracer.spec` | the repo | the PyInstaller recipe. It makes one folder, `dist/clause-tracer/`. On Linux it also writes `dropped.json`, the list of system libraries that stay out |
| `check_app.py` | the program, and the replies of `scripts/make_saved_replies.py --packaged` | one PASS or FAIL line for each check. It runs a whole review in the real window |
| `build_linux.py` | `dist/clause-tracer/`, `dropped.json`, the version and `SOURCE_DATE_EPOCH` | the `.deb` and the `.tar.gz` in `dist/` |
| `clause-tracer.desktop` | none | the menu entry of the `.deb` |
| `check_in_container.sh` | a system image, a Linux download and the replies | a whole review on another Linux system, with no network, on X11 and Wayland |
| `clause-tracer.iss` | `dist/clause-tracer/` and the version | the Inno Setup recipe of the Windows installer |
| `check_setup.py` | the Windows installer and the replies | one PASS or FAIL line for each check. It installs, runs and removes the app, and deletes its data, so it runs only on a test computer |

The unit tests are in `tests/`. The builds and their checks run in `.github/workflows/package.yml`, with saved replies: no AI call and no key.

## Build it on Linux

```bash
.venv/bin/uv sync --group shell --group shell-linux --group package
.venv/bin/uv run --no-sync python scripts/make_saved_replies.py replies.json --packaged
.venv/bin/uv run --no-sync pyinstaller --noconfirm installer/clause-tracer.spec
.venv/bin/uv run --no-sync python installer/check_app.py dist/clause-tracer/clause-tracer replies.json
```

PyGObject builds from source: it needs `libgirepository1.0-dev`, `libcairo2-dev` and `pkg-config` from the system.
