# ADR-0009: Wrap the engine in pywebview, talk over stdio, ship one-dir with Inno Setup

**Status:** Accepted (12 Nov 2026)
**Date:** 2026-11-11
**Deciders:** Project owner

## Context
[Spec 9](../spec.md) builds a command-line tool first, then wraps it as a desktop app with an installer for Linux and Windows. The Windows installer is built by GitHub Actions and tested in a Windows virtual machine. Before this decision, Spec 13 listed the desktop shell as open, framed as "Tauri or Electron". [ADR 0004](0004-code-layout.md) says the shell gets its own folder and ADR.

The [pipeline architecture report](../../reports/Clause%20Tracer%20pipeline%20architecture.md) compared Tauri, Electron, PySide6, pywebview and Briefcase, and left the engine transport open. [The v1 design decisions report](../../reports/Clause%20Tracer%20v1%20design%20decisions.md) decided the question by who can review the code. The developer reviews only Python and has no Windows machine. The HTML prototype already exists. Spec 8.1 allows no telemetry and no outbound host beyond OpenRouter and GitHub.

## Decision
The project owner accepted the following on 12 Nov 2026. It replaces Spec 13's "Tauri or Electron" framing.

- **Shell.** pywebview 6.x, reusing the HTML prototype. The Qt backend stays as a Linux escape hatch only.
- **UI to Python.** The UI calls `window.pywebview.api`, a narrow Python `js_api` facade.
- **Engine.** The facade spawns the same frozen executable with a `serve --stdio` sub-command. They exchange newline-delimited JSON carrying `protocol_version`. Cancel is a message, then terminate after a timeout. The child exits at end-of-file on stdin; on Windows, a Job Object with kill-on-close also guards it.
- **Packaging.** PyInstaller one-dir. Inno Setup on GitHub's `windows-latest` runner, carrying or fetching the WebView2 bootstrapper (replaced on 25 Dec 2026: the installer only checks for WebView2, see the last amendment).
- **Signing.** Release unsigned first, with published checksums. Then buy an individual OV certificate (about $99 a year) if the developer is outside the US and Canada.
- **Windows testing.** Build, silently install and drive the real WebView2 window in CI with Playwright for Python over CDP. A Windows 11 Enterprise 90-day evaluation VM under QEMU/KVM covers the manual SmartScreen and installer look.
- **Front-end tests.** pytest and Playwright for Python against the static pages with a fake `window.pywebview.api`, in Chromium and WebKit. One real-app smoke test under Xvfb on Linux.

## Options Considered

### Option A: pywebview, stdio child, PyInstaller one-dir, Inno Setup (chosen)
| Dimension | Assessment |
|-----------|------------|
| Complexity | Med: a Python facade, a child process and an installer script |
| Cost | Bundle size dominated by the NER model; start-up not measured |
| Scalability | Single user, not a scale question |
| Team familiarity | High: all shell code is Python or HTML |

**Pros:** reuses the prototype unchanged. Opens no listening port for the engine. Every mitigation is readable: strict CSP, `textContent` only, no remote URLs, downloads off, external links to the system browser, devtools off in release ([pywebview API](https://pywebview.flowrl.com/api/)).
**Cons:** no bundler, capability system or updater. Its security guide is two paragraphs.

### Option B: Tauri 2 with a Python sidecar
| Dimension | Assessment |
|-----------|------------|
| Complexity | High: Rust, capability JSON and a JS bridge |
| Cost | Smaller shell, which matters little next to a 32 MB to 400 MB model |
| Scalability | Single user, not a scale question |
| Team familiarity | Low: none of it is Python |

**Pros:** better installers, capabilities and an updater ([Tauri sidecar](https://v2.tauri.app/develop/sidecar/)).
**Cons:** unreviewable by the developer. Same system webviews, so no rendering gain. Its docs carry a "Linux Graphics Issues" page and there is an open blank-window report ([issue #15050](https://github.com/tauri-apps/tauri/issues/15050)); pywebview shares this Linux weak point, because both use WebKitGTK, so it is not a reason to prefer either.

### Option C: Electron with a Python child
| Dimension | Assessment |
|-----------|------------|
| Complexity | High: a Node layer and its security checklist |
| Cost | About 106 MB on Windows, per the earlier report |
| Scalability | Single user, not a scale question |
| Team familiarity | Low |

**Pros:** one Chromium everywhere.
**Cons:** large, and not Python.

### Option D: Localhost HTTP or WebSocket engine server
| Dimension | Assessment |
|-----------|------------|
| Complexity | Med: random port, token, Host checks |
| Cost | No extra package |
| Scalability | Single user, not a scale question |
| Team familiarity | High |

**Pros:** familiar web tooling.
**Cons:** invites DNS-rebinding and cross-origin attacks ([GitHub Blog](https://github.blog/security/application-security/dns-rebinding-attacks-explained-the-lookup-is-coming-from-inside-the-house/)). One developer reported start-up synchronisation pain.

One-file PyInstaller builds are out: they unpack on every launch, measured at 35 s for a data-science app ([Runcell](https://www.runcell.dev/blog/pyinstaller-vs-nuitka-benchmark)). Nuitka standalone stays a later answer to antivirus false positives.

## Trade-off Analysis
The pywebview, Tauri, attack and WebView2 facts are verified. The choices are judgement. The 35 s benchmark is macOS only, with no Windows antivirus cost measured, and there is no data for a spaCy bundle. A second source claimed Nuitka starts far faster but gave no method. Signing eligibility is verified: Azure Artifact Signing takes individuals only in the US or Canada, and SignPath needs an OSI licence, which FSL is not. Signing does not remove SmartScreen warnings at once. Whether Smart App Control blocks unsigned apps outright is not verified.

CI runs Windows Server 2025, not a Windows 10 or 11 client ([GitHub runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)), so it cannot show the consumer SmartScreen experience. The VM covers that, but must be rebuilt every 90 days, and its licence terms were not read in full.

Two points stay open. The prototype keeps theme and text size in browser storage, which `file://` may forget. pywebview's built-in server on 127.0.0.1 with a per-session token solves that but adds a port; whether the GTK bridge still uses an internal HTTP server in 6.x is unverified. The CDP debugging port must be impossible to enable in release builds. Other gaps: no start-up, memory or screen-reader figures; pywebview's licence file was not opened; Windows Job Objects from Python, JSON-RPC libraries, WiX, MSIX and Linux formats were not researched; axe-core integration was not verified.

## Consequences
- Easier: the CLI and the desktop app share one engine and one protocol.
- Easier: every release is built, installed and driven on Windows by CI, without the developer owning a Windows machine. This is a plan, not yet tried. CI runs a server edition of Windows, so the install warning a home user sees still needs a manual look on a 90-day evaluation machine, which must be rebuilt every 90 days.
- Harder: the project writes its own update notice, installer script and security rules.
- Revisit if antivirus flags the PyInstaller build (try Nuitka), or if start-up on the evaluation VM feels slow to a first-time user.

## Action Items
1. [x] Open pywebview's licence file and confirm it is BSD (stage 12c: the build of the app reads it for the licences page).
2. [ ] Check whether pywebview 6.x on GTK opens an internal HTTP server, and document any port bound to loopback.
3. [x] Make the CDP port unreachable in release builds and add a test for it (stage 12c).
4. [x] Measure start-up time and memory of a one-dir build with spaCy on Linux and the Windows VM. (Done in stage 12c, on GitHub's machines and not in the VM: the first page shows after 0.7 to 1.2 s on Linux and 1.5 to 1.6 s on Windows, the engine is ready after 1.3 to 1.8 s and 2.2 to 2.3 s, and the highest memory is about 1,050 MB and 830 MB. A first start after switching on is slower and was not measured. [The numbers](../plans/stage-12c-packaging-and-release.md#9-notes-for-the-next-stage).)
5. [x] Change Spec 13's shell item (done 12 Nov 2026).
6. [ ] Update Spec 9's signing text, and add the shell folder that ADR 0004 promises.
7. [ ] Gaps the research left, to close before the shell stage: no report was found of one developer shipping pywebview on both systems; the Qt fallback is unmeasured; orphan protection is untested; Wine, hourly cloud Windows machines and NSIS were not researched.

## Amendment (12 Nov 2026): Linux package, how pages load, and two licence notes

The owner decided three open points on 12 Nov 2026.

1. **Linux package: a `.deb` on GitHub Releases, plus a plain `tar.gz` for Fedora.** The `.deb` names WebKitGTK and PyGObject as system dependencies, so the system installs them, and the user gets a menu entry and a clean uninstall. AppImage lost: it still needs the system's WebKitGTK, and its menu entry and uninstall are manual. Flathub does not fit now: it requires builds entirely from source, rejects projects with little history, and forbids AI-assisted manifests ([Flathub requirements](https://docs.flathub.org/docs/for-app-authors/requirements)). Evidence is low to medium. **Before the shell stage, a trial must show that a PyInstaller build runs against the system's WebKitGTK.** A stock Debian 13 desktop does not have the WebKitGTK bindings installed, which is what the `.deb` dependency fixes.
2. **Pages load straight from files, with no local server.** Start pywebview with an absolute path and `http_server=False`. No port is opened. pywebview's built-in server would need a fixed port (42001) to keep browser storage, and it has no token, Host check or Origin check. The cost: with pywebview's default `private_mode=True`, browser storage is off, so theme and text size are saved by Python through the `js_api` facade and applied before each page loads. The prototype keeps using browser storage; the shell replaces those two calls. Set `ALLOW_FILE_URLS` to False explicitly, because pywebview's docs and code disagree on its default. This closes the open point on serving pages. It was read from pywebview's source, not run, and nothing was checked on Windows.
3. **PyGObject is allowed on Linux, by name.** PyGObject (LGPL-2.1 or later) is the bridge that lets Python open a GTK window. pywebview cannot open a window on Linux without it or Qt. The owner allowed it on 12 Nov 2026 as a named exception to the MIT, BSD and Apache rule, like pikepdf. With a `.deb` it comes from the user's system (corrected in part: PyGObject's Python module is bundled, see the amendment "Ubuntu 26.04 and Wayland" of 13 Nov 2026). List it on the third-party licences page.

Also checked that day:

- **pywebview's licence is BSD 3-Clause** (version 6.2.1 of 15 Apr 2026). Its other required packages are MIT or PSF. Avoid its PyQt6 extra, which is GPL or commercial. This closes action item 1.
- **The bridge needs no web server.** The GTK and WebView2 `js_api` bridges use native message handlers. Re-check this at the pinned version.
- **pywebview cannot block navigation to outside addresses.** Use a strict content security policy in each page, no outside links in the pages, a test for both, and one `js_api` call that opens a link in the system browser after the Spec 4.3 warning.
- **Pin the Windows CI image to `windows-2025`**, not `windows-latest`, which moves between versions over weeks.
- **Inno Setup has its own licence**, not an OSI one. It is free to use and is a build tool, not shipped code, so the runtime licence rule does not apply. It is preinstalled on the `windows-2025` image.

## Amendment (13 Nov 2026): the trial builds ran on Linux and Windows

Both trials are done. The scripts are under the tags `spike-windows-checks` (Windows) and `spike-local-archive` (Linux, with the full results file `spikes/linux/keep/RESULTS.md`). The branches behind the tags were never merged.

**Linux: a PyInstaller build does run against the system's WebKitGTK.** Tested on Debian 13 with pywebview 6.2.1, PyInstaller 6.22.3, PyGObject 3.50.0 and WebKitGTK 2.54.0. The app and both WebKit helper processes loaded the system's `libwebkit2gtk-4.1`, shown by the loader's own trace and by each process's memory map. It needs two things:

1. **Leave the whole GTK stack out of the bundle,** not only WebKitGTK: GTK, GLib, their plug-ins, type files and shared data. The bundle is then 16 MB. PyInstaller's defaults give 241 MB and mix bundled GTK libraries into the system's WebKit processes, which worked only because the build and the run were on the same machine.
2. **Undo PyInstaller's environment before the window code loads.** PyInstaller points about ten GTK variables and `LD_LIBRARY_PATH` into the bundle, and the WebKit helpers inherit them. The app must reset them in its own first lines; a PyInstaller runtime hook runs too early.

A trial `.deb` of 7 MB was built, unpacked and run. Its dependency line, with each entry checked against what the bundled files need:

`libc6 (>= 2.38), libwebkit2gtk-4.1-0, gir1.2-webkit2-4.1, gir1.2-gtk-3.0, libgirepository-1.0-1, libglib2.0-0t64, libcairo2, libcairo-gobject2, libffi8, libssl3t64, libbz2-1.0, liblzma5, zlib1g, libexpat1, libuuid1`

`gir1.2-webkit2-4.1` is required: without it the app refused to start. The bundle needs glibc 2.38 or newer, which comes from the build machine's Python. So **release builds must be made on the oldest system the app supports** (Ubuntu 24.04 has 2.39, Debian 13 has 2.41; Ubuntu 22.04 and Mint 21, at 2.35, would need an older build machine). *Update 13 Nov 2026: Ubuntu 22.04 and Mint 21 are not supported, so the oldest supported system is Ubuntu 24.04; see the last amendment.*

**Windows: everything passed** on GitHub's Windows Server 2025 and 2022 runners, both run from source and frozen with PyInstaller: pages load from files, the Python bridge works, a link to a second page works and preferences survive it, no listening socket is opened, and another local file can't be read.

**What both systems showed, and the app must now do:**

| Finding | Consequence |
| --- | --- |
| A plain link to an `https://` address loads **inside the app window**, on both systems. pywebview only sends `target="_blank"` links to the browser | The app needs its own guard that refuses any navigation away from its own files. This is a security requirement (Spec 8.4), with a test |
| A bare file path makes pywebview start a local web server, even with `http_server=False`. A `file://` address does not | Always pass a `file://` address. A test checks that no socket is listening |
| The Python bridge is injected with `eval`, so a page policy of `default-src 'self'` silently breaks it | The pages' policy is `default-src 'self'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'`. This is weaker than hoped. It is acceptable because pages load only the app's own files and never show AI or contract text as HTML |
| With file access between files turned off, a page can't `fetch` even its own sibling files | Pages get all data through the Python bridge, as designed |
| `localStorage` does not exist on Linux in private mode, and does on Windows | Preferences stay in Python, as decided on 12 Nov |
| PyInstaller 6 puts data files in `_internal/` | Load pages from there, not from beside the program |

**Not tested:** installing the `.deb` with `dpkg` or apt; a real desktop session (the Linux runs used a virtual screen with no network); Wayland; Ubuntu, Mint and Fedora; a Windows installer; the navigation guard itself. Action items 1 and 2 of this record's trial are closed; these remain for the shell stage.

## Amendment (13 Nov 2026): real installs on Ubuntu, Fedora and Windows, with one still-open puzzle

The items left untested above were tried for real, on GitHub Actions runners, which have real root (unlike the developer's own machine). Scripts are under the tags `spike-local-archive` (Linux) and `spike-windows-checks` (Windows). The branches behind them were never merged.

**Ubuntu, real `apt`/`.deb` install: the install itself works.** `apt-get install -y ./clause-tracer-trial.deb` really resolved dependencies and installed, on both Ubuntu 22.04 and 24.04. The `Depends:` line from the first trial needed one change for 22.04: it predates the "t64" package-rename, so `libglib2.0-0t64` becomes `libglib2.0-0`, `libssl3t64` becomes `libssl3`, and the glibc floor drops from `2.38` to `2.35`. Everything else matched. The desktop file, a clean `apt-get remove`, and the file layout all checked out.

**Fedora, real `dnf` install: fully works, including running the app.** `python3-gobject`, `gtk3`, `webkit2gtk4.1` and `xorg-x11-server-Xvfb` installed by name, the tar.gz-style layout under `/opt` ran under Xvfb, and every check passed: the Python bridge, the link to a second page, no listening socket, the host's own WebKitGTK loaded (not a bundled copy).

**Windows: a real Inno Setup installer works end to end.** A silent install (`/VERYSILENT`), without admin rights (`PrivilegesRequired=lowest`, which the installer quietly redirects to the user's own profile instead of `Program Files`), a Start Menu shortcut, running the app from its installed location, and a silent uninstall that leaves nothing behind. Inno Setup 6 was already on GitHub's Windows runner; nothing extra had to be installed.

**Still open: the app's window never starts under GitHub's Ubuntu CI runners.** The install succeeds, but running the installed app under a virtual screen times out with `WebViewException: Main window failed to start`, on both Ubuntu versions. Two likely causes were tried and neither fixed it: WebKitGTK's own process sandbox (bubblewrap-based, which some CI images restrict) turned off, and software-only GL rendering forced. Fedora's container has no GPU either and starts the window fine, so the cause isn't simply "no GPU". This looks like something specific to GitHub's Ubuntu CI image rather than Ubuntu itself, but that isn't proven. It needs a real Ubuntu desktop or VM to settle, which the developer doesn't have. **Update, the same day:** this puzzle is solved. See the next amendment.

**What this changes for the shell stage:** the `.deb`'s `Depends:` line needs the Ubuntu 22.04 variant above when that target is supported. *Update 13 Nov 2026: that target is not supported, so the 22.04 variant is not needed; see the last amendment.* The Windows installer can safely ask for no admin rights. The one open question — does the real app's window start on a real Ubuntu desktop — is the same trial script, just run somewhere with an actual screen; it is not a new unknown, only an unconfirmed one.

## Amendment (13 Nov 2026): the Ubuntu window puzzle solved, and Linux Mint

The window that "never starts" in the amendment above was not missing. It was late. The puzzle is solved, and the fix is in the app's own code.

**Cause.** pywebview 6.2.1 raises `Main window failed to start` when the window's `shown` event does not arrive within a hard-coded 20 seconds of the first API call. On GitHub's Ubuntu 22.04 and 24.04 runners the window showed after about 26 seconds. GTK was blocked for 25 seconds, the D-Bus default timeout, on a call to the desktop portal (`org.freedesktop.portal.Desktop`). The runner has a systemd user bus but no login session, and no `DISPLAY` is imported into it. So `xdg-desktop-portal-gtk` exits with "cannot open display", and the portal never answers. Ubuntu installs the portal through WebKitGTK's `Recommends:`. The Fedora container has no portal, so it never stalled.

**Not the cause:** the PyInstaller bundle, the environment reset in `use_host_gtk()`, WebKit's own process sandbox, and GPU or GL settings. The unfrozen app and a plain PyGObject and WebKit2 window both run on the runner.

**Fix, in the app's own code.** Before any pywebview API call, the app waits for the window's `shown` and `loaded` events, using its own longer timeout (90 seconds in the trial). With that wait, every job passes on Ubuntu 22.04 and 24.04, with the checks unchanged. The 25-second delay itself remains in that unusual environment.

**Who could meet the delay.** A normal GNOME, KDE, Xfce or Cinnamon login should not (not tested on a real desktop). The session owns the session manager and imports `DISPLAY`. A bare window manager started from a text console, or a session over ssh with the portal installed, could see a start-up delay of about 25 seconds. Two ways to remove the delay were tested and work: wrapping the app in `dbus-run-session`, or importing `DISPLAY` into the systemd user manager. Neither is adopted, because both change the user's session set-up. `GTK_USE_PORTAL=0` does not help.

**Linux Mint.** Linux Mint 22, with the Ubuntu 24.04 `Depends:` line, and Linux Mint 21.3, with the Ubuntu 22.04 line, both pass in containers. Each does a real `apt` install, starts the window, loads a page, makes a Python bridge round trip, and removes the package cleanly. The Mint containers have no systemd, so they do not exercise the portal path.

**Not verified:** a real Ubuntu or Mint desktop session, Wayland, and Ubuntu 26.04. GitHub's `ubuntu-latest` label is moving to Ubuntu 26, so the trial's checks pin `ubuntu-24.04`. Ubuntu 26.04 and Wayland were tried later the same day; see the next amendment.

**Rule for the shell stage (build stage 12).** Before the first pywebview call, the shell must wait for the window's `shown` and `loaded` events, with its own generous timeout. A release check should run the installed app both with and without a session bus.

The trial ran on a throwaway branch, kept as the tag `spike-packaging-linux-trial`. It was never merged.

## Amendment (13 Nov 2026): Ubuntu 26.04 and Wayland

Two of the items left open above were tried on GitHub's runners and in containers, with the trial app. The trial ran on a throwaway branch, kept as the tag `spike-packaging-linux-trial`. It was never merged.

**Ubuntu 26.04 passes.** GitHub has an `ubuntu-26.04` runner (26.04.1 LTS, glibc 2.43, Python 3.14). The `ubuntu-latest` label still resolves to 24.04.

- Ubuntu 26.04 still ships WebKitGTK 4.1 (`libwebkit2gtk-4.1-0` and `gir1.2-webkit2-4.1`, version 2.52.6) and GTK 3. The 4.0 packages are gone.
- One package moved. `python3-gi` now uses `libgirepository-2.0-0`. `libgirepository-1.0-1` is still in the archive but is not installed by default.
- A package built on 26.04 needs this `Depends:` line: `libc6 (>= 2.43), libwebkit2gtk-4.1-0, gir1.2-webkit2-4.1, gir1.2-gtk-3.0, libgirepository-2.0-0, libglib2.0-0t64, libcairo2, libcairo-gobject2, libffi8, libssl3t64, libbz2-1.0, liblzma5, zlib1g, libexpat1, libuuid1`. Compared with the 24.04 line, the only change is `libgirepository-1.0-1` becoming `libgirepository-2.0-0`, plus the glibc floor.
- pywebview 6.2.1 works with PyGObject 3.56 and girepository 2.0.
- The package built on 24.04 installs and runs on 26.04 unchanged. `apt` pulls in `libgirepository-1.0-1`. So one build serves 24.04 and 26.04 today. This holds only while Ubuntu keeps `libgirepository-1.0-1` in its archive.
- Installing a 26.04-built package on 24.04 was not tried, and should not work, because 24.04 has no `libgirepository-2.0-0`.
- Start-up on the 26.04 runner takes about 2 s inside a D-Bus session and about 27 s without one. This is the known portal stall, and it passes because of the app's own wait.

**Wayland passes.** The installed app ran under a headless Wayland compositor (weston, pixman renderer), with no X server, `DISPLAY` unset and `GDK_BACKEND=wayland`. Every run reported the GDK display type `GdkWaylandDisplay`, and the check required it.

- It passed on Ubuntu 24.04 and 26.04 runners, in `ubuntu:24.04` and `ubuntu:26.04` containers, and in a Fedora 41 container. The window, page load and Python bridge round trip all passed.
- No extra environment variable was needed. `LIBGL_ALWAYS_SOFTWARE=1` and `WEBKIT_DISABLE_DMABUF_RENDERER=1` were tried as separate runs. Neither is required.
- The launcher and the app never force X11.
- The portal stall is not tied to Wayland or X11. On runners without a login session, start-up took between 1 and 30 seconds on Wayland. In containers it took under half a second.

**Not verified:** a real GNOME, KDE or Cinnamon desktop session on Ubuntu or Mint. A headless compositor does not cover the real GPU path, the real desktop portal back ends, HiDPI, input methods, the clipboard, or starting the app from its menu entry. Only amd64 was tested.

**What this changes for the shell stage (build stage 12).** The `.deb` is still built on the oldest supported Ubuntu, as decided (Ubuntu 24.04, per the last amendment). That one build also covers 26.04 today. The release check should also install the package on the newest Ubuntu, so that the day Ubuntu drops `libgirepository-1.0-1` is noticed. The release check should run the app once under Wayland and once under X11.

**PyGObject is bundled, not taken from the system.** The earlier amendment's "comes from the user's system" is true only of the libraries around it. PyGObject's Python module (`gi`) is bundled, unchanged, inside the app, and the `.deb`'s `Depends:` line has no `python3-gi`. GTK, WebKitGTK, GLib, the girepository library and the typelibs come from the user's system. Its `_gi` extension links the system's girepository library, which is why the `Depends:` line names `libgirepository`.

## Amendment (13 Nov 2026): the oldest supported Linux

The project owner decided on 13 Nov 2026 which Linux systems version 1 supports.

- **Supported:** Ubuntu 24.04 and later, Linux Mint 22 and later, Debian 13, and Fedora through the plain `tar.gz` archive.
- **Not supported:** Ubuntu 22.04 and Linux Mint 21. Their glibc (2.35) is older than the 2.38 the bundle needs, and supporting them would mean a second build machine and a second `Depends:` line.
- **One Linux build, made on Ubuntu 24.04**, with one `Depends:` line: the one with the `t64` names from the first trial amendment. The 22.04 variant in the amendment of 13 Nov 2026 about real installs is not used.
- **Release checks:** install the `.deb` on Ubuntu 24.04 and on the newest Ubuntu ([testing strategy](../testing-strategy.md) section 12).
- **History, not changed:** the trial results for Ubuntu 22.04 and Linux Mint 21.3 above stay as they are. They show what an older target would have cost. They do not promise support.

The oldest supported Windows version was still open that day. It is decided in the last amendment.

## Note (3 Dec 2026)

Terminating the engine after a timeout applies only when the whole app closes; a cancel stops one review (stage 6 plan, Q-A1).

## Amendment (25 Dec 2026): a trial build of the real app, and six packaging decisions

A trial build of the real app passed on Ubuntu 24.04 and on Windows Server 2025. What it showed, and what it did not test, is in [the stage 12c research](../../reports/Stage%2012c%20packaging%20and%20release%20research.md). The owner decided on 25 Dec 2026:

1. **Windows testing.** The app's own self test drives the installed app's real window. This replaces Playwright over the debugging port, which stays closed in every build. Playwright still tests the pages.
2. **PyGObject.** It is pinned to 3.50.0 in `uv.lock`, in a dependency group of its own, for Linux only.
3. **Fedora.** There is still one Linux build. It carries `libbz2`, because Fedora does not have the library name that the Ubuntu build asks for. The archive is tested on Fedora before a release.
4. **Closing on Windows.** The app holds a named mutex until its process ends, so setup and uninstall ask the user to close the app first (`AppMutex`).
5. **The debugging port.** At start the app removes every `WEBVIEW2_` environment variable. Tests cover the variable and the registry route. If the registry route opens the port, action item 3 cannot be met as written, and the question goes back to the owner.
6. **The job object.** It is built as decided above. The trial's kill tests passed without it, so it is a second safety.

The size of the app stays as measured, about 240 to 290 MB to download. One numpy library that is in the Linux build twice is removed if every check still passes.

The `Depends:` line of the real app differs from the trial line above. The current line is in [the stage 12c research](../../reports/Stage%2012c%20packaging%20and%20release%20research.md); without Python's `readline` module, it no longer needs `libreadline8t64`.

## Amendment (25 Dec 2026): the oldest supported Windows

The owner decided on 25 Dec 2026 that version 1 supports **Windows 11 only**. The installer refuses an older version and says why (a check of the build number in the setup script, because `MinVersion` would show Inno Setup's own words). The reasons: the evaluation machine above is Windows 11, and the CI machine is a server edition, so nothing in the plan can prove Windows 10. Microsoft ended normal support for Windows 10 on 14 Oct 2025. Windows 10 22H2 can be added later if a machine to test it on becomes available.

## Amendment (25 Dec 2026): the installer only checks for WebView2

The owner decided on 25 Dec 2026 that the installer neither carries nor downloads the WebView2 bootstrapper. It checks the two registry values that Microsoft documents. If WebView2 is missing, it says so, shows a link to Microsoft's download page and stops. Windows 11 includes WebView2, so this is rare, and the installer never contacts another host itself (Spec 8.1).
