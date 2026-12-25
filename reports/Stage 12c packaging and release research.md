# Stage 12c packaging and release research

25 Dec 2026. What a trial build of the real app showed, how proven programs package and release a desktop app, and what that means for the open questions of stage 12c. This is evidence, not a decision: the owner and the plan decide. The searches used general terms only, with no detail of this project. Pages were fetched on 25 Dec 2026 unless a line says "summary only", which means that only a search summary was read.

**In short.** The real app works from an installer on Ubuntu 24.04 and on Windows Server 2025. Both ran a whole review of the sample contract on saved replies, with no AI call. The trial also found work that the outline does not name. The packaged copies of `pikepdf` and PyGObject are not complete, a failed start shows no reason, the Ubuntu build asks for a library name that Fedora does not have, and closing on Windows takes 8 seconds.

## 1. The trial build

Four runs on GitHub, on the branch `spike/packaging-real-app`, which is never merged. The last run ([51816463528](https://github.com/mohamed-benoughidene/clause-tracer/actions/runs/51816463528)) passed in every job. It used Python 3.12 and PyInstaller 6.22.3. The app's own code was not changed; a trial entry file did the work that the plan must add.

### What works

| Check, in the installed app | Ubuntu 24.04 | Windows Server 2025 |
| --- | --- | --- |
| Name finder, language check, encrypted store | Passed | Passed |
| PDF, Word and text read in the child process | Passed | Passed |
| System password store | Passed, with an unlocked store | Passed |
| Passphrase when there is no store | Passed | Not needed |
| Whole review on saved replies, and both PDF reports | Passed | Passed |
| Window opens; a draft is made and confirmed | Passed | Passed |
| No open network port | Passed | Passed |
| No process left after the app is killed during a run or a file read | Passed | Passed |
| Clean uninstall of the app folder | Not run | Passed |

The whole review ran in the engine, not by clicks in the window. Its label counts include two repeated answers (see "Saved replies" below), so they are not the expected answers of an acceptance test.

### Measured

These are times on GitHub's machines, not on a home computer. The app had already run on each machine, so a first start after switching on will be slower.

| Measure | Linux | Windows |
| --- | --- | --- |
| Download | 287 to 288 MB (`.deb`) | 236 MB (installer) |
| Installed | 796 MB | 669 MB |
| Of that, the language detector (Lingua) | 306 MB | 305 MB |
| Install time | Not measured | 28 to 29 s |
| First page visible | 0.7 to 1.2 s | 1.5 to 1.6 s |
| Engine ready | 1.3 to 1.8 s | 2.2 to 2.3 s |
| Highest memory, window and engine | about 1,050 MB | about 830 MB |

Memory is the sum over all processes, so memory that they share is counted more than once.

### What the plan must add

1. **One entry point.** `lifecycle.py` starts `python -m clause_tracer.cli`, which does not exist in a packaged app. The packaged program must choose between the file reader, the engine and the window.
2. **Missing output streams on Windows.** A windowed program has no standard input, output or error. The shell's last lines use them and would fail.
3. **GTK settings on Linux.** The app must undo PyInstaller's settings in its first lines, as ADR 0009 says. No code does this yet.
4. **Filter libraries by their source path.** A filter on names alone can drop a library that a Python package brings itself.
5. **Fedora.** The Ubuntu build asks for `libbz2.so.1.0`. Fedora's package gives only `libbz2.so.1` ([Fedora package data](https://mdapi.fedoraproject.org/rawhide/pkg/bzip2-libs), read for the development version). PyPy met the same fault ([pypy-dev](https://www.python.org/pipermail/pypy-dev/2018-January/015437.html), summary only). The app was not run on Fedora.
6. **Slow close on Windows.** The engine stops in 0.2 s, but the program stays for 8 more seconds. The likely cause is pywebview, which waits for the browser and then removes its private folder. This is not proven.
7. **A start that fails or waits shows no reason.** `lifecycle.py` writes "The engine did not start." to standard error, which a packaged user never sees. With a locked password store on Linux, the system shows its own unlock dialog and the engine waits for up to 10 minutes. The trial did not check what the page shows meanwhile.
8. **`pikepdf` and PyGObject are not shipped complete.** Every shipped file equals the original. But 68 of the 114 `pikepdf` files and 7 of the 30 PyGObject files are left out, because PyInstaller takes only the modules that it sees in use. Most of the left-out `pikepdf` files looked at are type hints, but modules are missing too, such as `gi/events.py`. ADR 0016 says "ship `pikepdf` unchanged", so the build must collect both packages whole, and the test must fail on an absent file.
9. **The `Depends:` line changes.** The real app needs `libc6 (>= 2.38), gir1.2-gtk-3.0, gir1.2-webkit2-4.1, libbz2-1.0, libcairo-gobject2, libcairo2, libffi8, libgcc-s1, libgirepository-1.0-1, libglib2.0-0t64, liblzma5, libreadline8t64, libsqlite3-0, libssl3t64, libstdc++6, libuuid1, libwebkit2gtk-4.1-0, zlib1g`. Against ADR 0009 this adds four names and drops `libexpat1`.
10. **Leave out Python's `readline` module.** It is what asks for `libreadline8t64`. GNU Readline is under the GPL, and the window has no use for it.
11. **A numpy library is in the Linux build twice** (25 MB).

### Saved replies

- One file serves both systems: Linux and Windows made the same 38 requests.
- The name finder hides ordinary words such as "Agreement". This limit is already recorded in the [`privacy` README](../src/clause_tracer/privacy/README.md). Two hand-written replies quote the original words, so the quote check refused them and the app asked again. The trial repeated the first answer. The final file needs corrected replies. This says nothing about real AI replies.

### The debugging port

- With pywebview's own setting, the port opened, so the test can see an open port.
- With only the outside variable `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS`, the port stayed closed, even when the app kept the variable.
- Microsoft says otherwise: arguments from the environment or the registry are appended to the app's own ([Win32 reference](https://learn.microsoft.com/en-us/microsoft-edge/webview2/reference/win32/webview2-idl)). The trial does not explain the difference. **Treat both routes as open** until a test proves them closed. The registry route was not tried. GitHub's Windows account is an administrator, so the result may differ for a normal account.

### Reproducible Linux build

Two builds on one machine, and builds on two separate machines, gave the same files. The `.deb` file itself was not compared.

### Not tested

| Gap | Closed by |
| --- | --- |
| Fedora, where only `libbz2` was looked up; Wayland, no session bus, and the newest Ubuntu with the real app | The Linux milestone |
| The outgoing connections of the packaged app, on both systems | The release checks |
| Windows 10 or 11; an install from an account without admin rights; a computer without WebView2; the registry route of the port | The Windows milestone, and the evaluation machine |
| Uninstall with saved reviews on the computer | The uninstall milestone |
| A whole review inside the packaged window | The answer to question 1 |

## 2. What the sources show

### Uninstall and the user's data

- Inno Setup runs script code at `usUninstall` and `usPostUninstall` ([events](https://jrsoftware.org/ishelp/topic_scriptevents.htm)). `UninstallSilent` tells the script that nobody is there to answer ([help](https://jrsoftware.org/ishelp/topic_isxfunc_uninstallsilent.htm)).
- Stellarium asks whether to delete the user's data. Its question also stopped silent uninstalls until version 0.20.4 ([question 693124](https://answers.launchpad.net/stellarium/+question/693124)).
- `AppMutex` makes setup and uninstall ask the user to close a running app first ([help](https://jrsoftware.org/ishelp/topic_setup_appmutex.htm)).
- On Debian, list messages say that a package must not touch home folders ([debian-devel, 2008](https://lists.debian.org/debian-devel/2008/06/msg00100.html), summary only). The policy chapter on maintainer scripts gives no rule on home folders.
- No source was found for an app that keeps its key in the system password store and removes it on uninstall.

**A fact of this app:** the main key has one fixed name in the password store, whatever the data folder is. If an uninstaller removes the key and leaves any data folder, those reviews can never be opened again.

### WebView2

- Windows 11 includes it. Some Windows 10 computers do not have it, so Microsoft advises a check of two registry values ([distribution](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution)).
- The bootstrapper is about 2 MB. It can be packaged with an app or downloaded by the installer. In both cases it downloads WebView2 from Microsoft. Without admin rights it installs for one user.

### Windows versions

- Windows 10 support ended on 14 Oct 2025; 22H2 is its last version ([lifecycle](https://learn.microsoft.com/en-us/lifecycle/products/windows-10-home-and-pro)).
- Edge and WebView2 get updates on Windows 10 22H2 until at least October 2028 ([supported systems](https://learn.microsoft.com/en-us/deployedge/microsoft-edge-supported-operating-systems)).

### Signing and release

- Apache tells release managers to sign on the machine where the private key is, protected by a good passphrase, and never to store the key on Apache's servers ([release signing](https://infra.apache.org/release-signing)). GNOME says one key, kept private, for every release ([handbook](https://handbook.gnome.org/maintainers/signing-releases.html)).
- The other model gives the build system a signing key ([OpenStack](https://ci.openstack.org/signing.html), summary only).
- GitHub advises: make a draft, attach every file, then publish. An immutable release locks its files and its tag, and gets an attestation of its own ([immutable releases](https://docs.github.com/en/code-security/concepts/supply-chain-security/immutable-releases)). So the signature must be attached before publishing.
- `cyclonedx-py` lists the packages of an environment ([usage](https://cyclonedx-bom-tool.readthedocs.io/en/stable/usage.html), summary only). It is a build tool under Apache-2.0. It cannot see C libraries inside a wheel, such as SQLCipher and OpenSSL; that is an inference, not a source.
- PyGObject 3.50.0 is on PyPI as source only. So "the wheel's own hashes" (Spec 8.4) are the hashes of a wheel that the project builds. The hash of the source archive in `uv.lock` is what shows that it is unchanged.

## 3. Where no source helps

- Words for a window that waits on the system's unlock dialog.
- Removing a key from the password store during an uninstall.
- Driving a packaged WebView2 app on Windows with the debugging port off.
- A list of parts for a PyInstaller build.

## 4. Recommendations

Each row gives the recommendation, the main alternative and the goal it serves. "Owner" means that the question needs the owner ([plans README](../docs/plans/README.md#who-answers-a-question)). "Planner" means the brief is enough.

| # | Question | Recommendation | Main alternative | Goal | Who |
| --- | --- | --- | --- | --- | --- |
| 1 | What counts as "a full review runs from the installer" while sending is closed? | A test runs a whole review on saved replies in the installed app's real window, through the same bridge as the pages, on both systems. This is new work: today the self test only makes and confirms a draft. The page tests keep the clicks. One person clicks through once, in the Windows virtual machine that Spec 11 names, before the first public release | A test that clicks through every page of the installed app | Spec 11, 15.12 | Owner |
| 2 | How does 12c end? | With a draft release on GitHub that only the project can see. The public release waits for sending, "Add a clause" and the steps of Spec 10. Opening sending becomes a short stage of its own; no stage owns it today | A public release that works on the sample only | Spec 10, the budget | Owner |
| 3 | Uninstall | Build the "Delete everything" action that Spec 14 and [ux-copy](../docs/ux-copy.md) already describe for Settings. The Windows uninstaller offers the same action before it removes the program, with "keep" as the default, and a silent uninstall keeps everything. On Linux the package never touches home folders, so the app offers it in Settings only. That narrows the promise in Spec 8.3 on Linux | Only the action in Settings, on both systems | Spec 8.3 | Owner (flow, a changed promise) |
| 4 | Driving the window on Windows | The app's own self test, already in the shell and proven by the trial. The debugging port stays off | A second, test-only build with the port on | Spec 8.4 | Owner (changes ADR 0009 and testing strategy section 9, which plan Playwright, pictures and video) |
| 5 | WebView2 | Carry the bootstrapper, and run it only when WebView2 is missing. Say on the download page that it contacts Microsoft. Its licence is not read yet. Question 7 comes first: Windows 11 already includes WebView2 | The installer stops and links to Microsoft's page | Spec 8.1 | Owner |
| 6 | The signing key | On the owner's computer, with a passphrase and an offline copy. GitHub builds the draft; the owner checks the attestation, signs `SHA256SUMS`, attaches the signature and publishes. The public key carries GitHub's no-reply address, not a private one | A key stored on GitHub | ADR 0014 | Owner |
| 7 | Oldest Windows | Windows 11 only. The evaluation machine of ADR 0009 is Windows 11, so nothing in the plan can prove Windows 10 | Windows 10 22H2 as well, if someone has a machine to test it on | Spec 9 | Owner |
| 8 | Release page and first version | GitHub Releases of this repo. `0.9.0` for the draft and `1.0.0` for the first public release | `0.1.0` first | ADR 0014 | Owner |
| 9 | PyGObject in `uv.lock` | Add it in a dependency group of its own, for Linux only, pinned to 3.50.0 with its hash. It is built from source, so other jobs must not need its build packages | Install it by hand in each job, as now | ADR 0014 | Owner |
| 10 | Licences page | A script builds the list from the packaged files, and the owner approves the words. A test fails when a packaged library has no entry | A list written by hand | Spec 8.4, ADR 0016 | Owner (words) |
| 11 | A start that fails or waits | The first page gives the reason: the system asks for the password store, or the engine could not start | Give up after a time limit and close the window | Spec 8.3 | Owner (words) |
| 12 | The "Mixed" banner | Move it to the stage that opens sending. It can only appear after private mode is turned off during a real run, and that control is not built | Build the control and the banner now, on saved replies | Spec 8.2 | Owner (scope) |
| 13 | "Try a sample contract" | Follow Spec 14.1 row 1: a practice review with ready-made results, no key and no cost, and one label that is wrong on purpose. The engine has no such review today, so it is a milestone, not a button | Move it to a later stage | Spec 3, 14.1 | Owner (scope, planted label) |
| 14 | "Why this matters" notes in the editor | Keep refusing notes in an imported file; allow them for the user's own saved playbook | Allow them everywhere | Spec 4.1, 8.4 | Owner |
| 15 | Join or cut clauses in the window | The engine can do both. The prototype and the copy deck already have the buttons, the keys and the words (the 12b plan says otherwise, and that is wrong). Build the buttons, the keys and Undo. Leave out dragging and the "One box looks cut" card, which needs a finder that the engine does not have | Build all four | Spec 14.1 row 4 | Owner (what is left out) |
| 16 | Fedora | Ship `libbz2` inside the same Linux build, and test the archive on Fedora | A second build made on Fedora | ADR 0009, one Linux build | Planner |
| 17 | Slow close on Windows | Hold an `AppMutex` until the program ends, so setup and uninstall ask the user to close the app. Test what a silent uninstall does then. Find the cause in a task with a time limit | Accept 8 seconds | Spec 9 | Planner |
| 18 | The debugging port | Remove every `WEBVIEW2_` variable at start, and test both routes. If the registry route opens the port, action 3 of ADR 0009 cannot be met as written, and the question goes to the owner | Check the port at start and refuse to run | ADR 0009, ADR 0014 | Planner |
| 19 | The parts list (SBOM) | Make it from an environment with only the shipped packages, and add the C libraries from a checked list | List every package of the build environment | ADR 0014 | Planner |
| 20 | The Windows job object | Build it, as ADR 0009 says. The kill tests passed without it, so it is a second safety | Drop it and change ADR 0009 | ADR 0009 | Planner |
| 21 | Size | Record the measured size. Remove the second numpy library if every check still passes | Replace the language detector (ADR 0017) | Spec 13 | Planner |

**Answers (25 Dec 2026).** The owner accepted rows 1, 2, 3, 4, 6 to 9, 12 to 14 and 16 to 21. Row 5 changed: the installer only checks for WebView2. Row 15 changed: the whole screen is built. Rows 10 and 11 come with their milestone. The decisions are in ADR 0009, ADR 0014, the spec and the system design.

## 5. Docs to correct

- Spec 13 and system design 13 call the page pictures open. The owner decided on 19 Dec 2026 that stage 12b shows text sheets ([12b plan](../docs/plans/stage-12b-shell.md)).
- The AI Act Service Desk replied on 20 Nov 2026. Spec 13, system design 13 and ADR 0016 still say that there is no reply. What the reply means is the owner's question.
- System design 15.12 calls the words for `word_alt_chunk` open. They were decided on 3 Dec 2026.
- System design 13 calls the first stage of the running screen open. It was decided on 19 Dec 2026.
