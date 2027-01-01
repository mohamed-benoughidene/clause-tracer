# installer

Turns the repo into the installed app and checks the result (ADR 0009, ADR 0014). Nothing here is part of the app itself, except `entry.py`.

| File | Input | Output |
| --- | --- | --- |
| `entry.py` | the command line of the installed app | the one program: `--read-child` and `serve` run the engine package, `delete-everything --yes` deletes the data of this user for the uninstaller, and anything else opens the window. It cleans the environment first: the system's own GTK on Linux, and no WebView2 setting from outside on Windows |
| `clause-tracer.spec` | the repo | the PyInstaller recipe. It makes one folder, `dist/clause-tracer/`. On Linux it also writes `dropped.json`, the list of system libraries that stay out |
| `check_app.py` | the program, and the replies of `scripts/make_saved_replies.py --packaged` | one PASS or FAIL line for each check. It runs a whole review in the real window |
| `journeys.py` | none on its own | the journeys of a person, shared by the two drivers: `new-installation`, the Linux `update`, and the parts (the first page, the contract, the labels, the note, the message, the PDF, a restart). It knows the roles and the words of Spec 14.5 and of ux-copy, and nothing of the system. It runs only through a driver |
| `drive_app.py` | the installed app, the replies, and for the update the two `.deb` files | a PASS or FAIL line for one journey, and a picture after each step. It finds each control by its role and its words in the accessibility tree, and uses the real mouse, keyboard and clipboard. It runs `journeys.py` on Linux: `new-installation` goes from the first start to a restart, and `update` goes from 0.9.0 to this version. It takes over the screen and installs packages, so it runs only on a test computer |
| `drive_windows.py` | the Windows installer of this version (and for `update` of 0.9.0), and the replies of each | a PASS or FAIL line for one journey, and a picture and control tree after each step. It runs `journeys.py` on Windows through UI Automation (the .NET accessibility client, loaded by its path in the global cache), with the mouse and keys sent by `mouse_event` and `keybd_event`. A drag ends on the middle letters of its first and last word, in the row of the one-line text node that holds the words, because Windows gives wrong rectangles for words inside a page. The journeys are `new-installation`, `windows-line-ends` (a contract with Windows line ends, in a folder with a space and an accent) and `update`, which makes a draft in 0.9.0, goes Home there, and goes on in this version from its first page, because 0.9.0 on Windows sends a review page back when its Continue is pressed. It installs and removes the app for this user, so it runs only on a test computer |
| `check_service.py` | the packaged program | one PASS or FAIL line. It starts the engine with a data folder of its own and sends one invented key. PASS means OpenRouter refused the key (`key_rejected`), so the app reached it. It needs a network and runs in the `package` workflow only |
| `build_linux.py` | `dist/clause-tracer/`, `dropped.json`, the version and `SOURCE_DATE_EPOCH` | the `.deb` and the `.tar.gz` in `dist/` |
| `clause-tracer.desktop` | none | the menu entry of the `.deb` |
| `check_in_container.sh` | a system image, a Linux download and the replies | a whole review on another Linux system, with no network, on X11 and Wayland |
| `clause-tracer.iss` | `dist/clause-tracer/` and the version | the Inno Setup recipe of the Windows installer |
| `check_setup.py` | the Windows installer and the replies | one PASS or FAIL line for each check. It installs, runs and removes the app, and deletes its data, so it runs only on a test computer |

| `licences.py` | the paths of every file in the app | the licences page and the `licences/` folder of the app, and the SBOM of this system in `dist/`. A file that belongs to nobody, a package with no licence text, or a licence that isn't allowed stops the build |
| `licences/` | none | licence texts that their packages leave out (`proxy-tools`, `presidio-analyzer`, PyGObject, `pycairo` and Microsoft's WebView2 SDK), copied from their own source archives on 25 Dec 2026 |
| `release_files.py` | the version, the three downloads, the two SBOMs and `uv.lock` | one folder with every file of a release and `SHA256SUMS` |
| `release-notes.md` | the version | the words of a release on GitHub |

The unit tests are in `tests/`. The builds and their checks run in `.github/workflows/package.yml`, with saved replies: no AI call and no key. A version tag starts `.github/workflows/release.yml`, which runs the same workflow and makes a draft release from the files that it checked.

## Build it on Linux

```bash
.venv/bin/uv sync --group shell --group shell-linux --group package
.venv/bin/uv run --no-sync python scripts/make_saved_replies.py replies.json --packaged
.venv/bin/uv run --no-sync pyinstaller --noconfirm installer/clause-tracer.spec
.venv/bin/uv run --no-sync python installer/check_app.py dist/clause-tracer/clause-tracer replies.json
```

PyGObject builds from source: it needs `libgirepository1.0-dev`, `libcairo2-dev` and `pkg-config` from the system.

## Make a release

1. Set the same version in `pyproject.toml`, `src/clause_tracer/__init__.py` and `shell/clause_tracer_shell/lifecycle.py`, run `uv lock`, and merge that change. A test checks that the three are equal.
2. Put the tag `v` and the version on that commit of `main`, and push the tag. The workflow makes a private draft.
3. Download `SHA256SUMS` from the draft and sign it on your own computer: `gpg --armor --detach-sign SHA256SUMS`. Add `SHA256SUMS.asc` to the draft.
4. Test the files of the draft. Then publish the draft, or delete it.

## Known limits

- **The package workflow does not start for a change in `src/` only.** Its paths are `installer/`, `shell/`, `pyproject.toml`, `uv.lock` and the workflow itself. So the journeys in the installed app do not run on such a pull request. Start the workflow `package` by hand before a change in `src/` that can change what a person sees is merged.
- **Windows at home is not tested.** GitHub's computers run Windows Server 2025, with one screen and no display scaling. The warning of SmartScreen is not tested. A person checks these before `1.0.0`.
- **The update on Windows starts from a draft**, not from a finished review as on Linux, because 0.9.0 goes back to Home on every review page there.
- **The download of a package is kept for one day** on GitHub, so a later test needs a new run.
