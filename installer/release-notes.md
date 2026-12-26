Clause Tracer checks a contract against your own playbook and shows the evidence for every label. It runs on your computer.

## Which file

| Your computer | File |
| --- | --- |
| Windows 11 | `clause-tracer-{version}-windows-setup.exe` |
| Ubuntu 24.04 or later, Linux Mint 22 or later, Debian 13 | `clause-tracer_{version}_amd64.deb` |
| Fedora | `clause-tracer-{version}-linux-x86_64.tar.gz` |

**Windows shows a warning.** The installer isn't signed yet, so Windows may say that it "protected your PC". Check the file first, as below. Then choose **More info** and **Run anyway**.

**Ubuntu, Linux Mint and Debian.** Open a terminal in the folder of the file:

```
sudo apt install ./clause-tracer_{version}_amd64.deb
```

**Fedora.** Install the parts that the window needs, then unpack the file and start the app from its folder:

```
sudo dnf install webkit2gtk4.1 gtk3 gobject-introspection openssl3-libs
tar -xzf clause-tracer-{version}-linux-x86_64.tar.gz
./clause-tracer/clause-tracer
```

## Remove it

On Windows, the uninstaller asks whether to delete your reviews too. On Linux, removing the app keeps them. To delete them, open Settings and choose **Delete everything** before you remove the app.

## Check the file before you open it

`SHA256SUMS` holds the checksum of each file, and `SHA256SUMS.asc` is its signature. Put all of them in one folder.

On Linux, check the signature first, then the file:

```
curl -fsSL https://github.com/mohamed-benoughidene.gpg | gpg --import
gpg --verify SHA256SUMS.asc SHA256SUMS
sha256sum --ignore-missing --check SHA256SUMS
```

`gpg` says "Good signature". It also warns that the key isn't certified, because your computer has never seen it before.

On Windows, in PowerShell, run `Get-FileHash clause-tracer-{version}-windows-setup.exe`. Compare the result with the line in `SHA256SUMS`.

With the GitHub command line: `gh attestation verify FILE --repo mohamed-benoughidene/clause-tracer` shows that GitHub built the file from this source code.

## Licences

Clause Tracer is source available under the Functional Source License. The app lists every library in it under Help, Third-party licences. `pikepdf` is under the MPL-2.0, and the source of the exact version in the app is attached here. `clause-tracer-{version}-windows-sbom.cdx.json` and `clause-tracer-{version}-linux-sbom.cdx.json` list the parts of each app, for tools that read such lists.

Clause Tracer isn't a lawyer, and this isn't legal advice.
