# installer

Turns the repo into the installed app and checks the result (ADR 0009, ADR 0014). Nothing here is part of the app itself, except `entry.py`.

| File | Input | Output |
| --- | --- | --- |
| `entry.py` | the command line of the installed app | the one program: `--read-child` and `serve` run the engine package, `delete-everything --yes` deletes the data of this user for the uninstaller, and anything else opens the window. It cleans the environment first: the system's own GTK on Linux, and no WebView2 setting from outside on Windows |
| `clause-tracer.spec` | the repo | the PyInstaller recipe. It makes one folder, `dist/clause-tracer/`. On Linux it also writes `dropped.json`, the list of system libraries that stay out |
| `check_app.py` | the program, and the replies of `scripts/make_saved_replies.py --packaged` | one PASS or FAIL line for each check. It runs a whole review in the real window |
| `drive_app.py` | the installed app, the replies, and for the update the two `.deb` files | a PASS or FAIL line for one journey, and a picture after each step. It finds each control by its role and its words in the accessibility tree, and uses the real mouse, keyboard and clipboard. The journey `new-installation` goes from the first start to a restart, and `update` goes from 0.9.0 to this version. It takes over the screen and installs packages, so it runs only on a test computer |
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
