# Installing drift

drift has two parts:

1. **The extension**, in your browser: Chrome, Edge, Brave, Vivaldi or another Chromium browser.
2. **drift-host**, a small companion app that talks to your TV. The browser starts it when drift needs it; it doesn't
   run otherwise.

Install both, then open the drift popup. If drift-host is missing, the popup says so and offers the download.

## 1. The extension

Install it from the [Chrome Web Store](https://chromewebstore.google.com/detail/drift/oggklijkemjdmchnglnfodcbicpjcmdn); it also works in Edge, Brave and other Chromium browsers.

To try a beta that is not in the store yet, each [release](https://github.com/Alex-Fix/drift/releases) has the
extension as `drift-extension-<version>-unpacked.zip`:

1. Unzip it into a folder you'll keep.
2. Open `chrome://extensions` (or `edge://extensions`, `brave://extensions`), and turn on **Developer mode**.
3. Click **Load unpacked** and choose that folder.

## 2. drift-host

Download the file for your system from the [latest release](https://github.com/Alex-Fix/drift/releases/latest).

### macOS

Download the installer that matches your Mac: Apple menu → **About This Mac**.

- "Chip: Apple M…" (M1 and later): `…-macos-arm64.pkg`.
- "Processor: Intel…": `…-macos-x86_64.pkg`.

Use the matching one: the Apple Silicon installer won't run on an Intel Mac.

The installer isn't signed by Apple yet, so macOS stops it the first time:

1. Double-click the `.pkg`. macOS says it can't verify it: click **Done**.
2. Open **System Settings → Privacy & Security** and scroll down. Next to "drift-host… was blocked to protect your
   Mac", click **Open Anyway**, then confirm with your password or Touch ID.
3. The installer opens: **Continue**, accept the licence, **Install**.

drift-host goes to `/Library/Application Support/drift` and registers itself with your browsers for every user on the
Mac.

### Windows

Run `drift-host-<version>-windows-x64-setup.exe`. It installs for your user only and needs no administrator rights.

Because the installer isn't signed yet, Windows may show **"Windows protected your PC"**. Click **More info**, then
**Run anyway**.

### Linux

Debian, Ubuntu and similar:

```bash
sudo apt install ./drift-host_<version>_amd64.deb
```

Fedora, openSUSE and similar:

```bash
sudo dnf install ./drift-host-<version>-1.x86_64.rpm
```

drift-host goes to `/opt/drift` and registers itself with Chrome, Chromium, Edge, Brave and Vivaldi for every user.

### Check your download (optional)

Each release lists the SHA-256 of every file in `SHA256SUMS`. In the folder with your download:

- macOS and Linux: `shasum -a 256 -c SHA256SUMS --ignore-missing` (it prints `OK` for your file)
- Windows (PowerShell): `Get-FileHash .\drift-host-<version>-windows-x64-setup.exe`, then compare with `SHA256SUMS`

Every file also has a build-provenance attestation, proving it was built by drift's release workflow from this
repository: `gh attestation verify <file> --repo Alex-Fix/drift` (with the [GitHub CLI](https://cli.github.com)).

## 3. First use

1. Open a page with a video and click the drift icon. (If the popup was open while you installed drift-host, close it
   and open it again.)
2. Pick your TV. The first time, click **Pair…**: your TV shows a PIN, which you type into the popup.
3. Click **Send to TV**.

## Troubleshooting

**The popup still says "drift needs its companion app".** Close the popup and open it again. If that doesn't help,
restart the browser: it may have started before drift-host was installed.

**My TV isn't listed.**
- Is the TV on, with AirPlay turned on in its settings?
- Are your computer and TV on the same network? Guest networks and some routers ("client isolation", "AP
  isolation") keep devices apart and hide the TV.
- drift works with AirPlay 2 TVs that pair with a PIN. Apple TV and Macs need Apple's FairPlay, which drift doesn't
  support; they're shown as "can't mirror".
- On a Mac, open **System Settings › Privacy & Security › Local Network** and allow your browser and drift-host if
  they are listed. A blocked search shows `No route to host` in the log (below).

**The TV takes a while after the last video.** Some TVs need up to 20 seconds before they accept a new session;
drift waits and retries by itself.

**Vivaldi doesn't find drift-host.** Vivaldi is supported on a best-effort basis: it isn't open source, so where it
looks for companion apps couldn't be checked. Please [open an issue](https://github.com/Alex-Fix/drift/issues) with
your system and Vivaldi version.

**Something else.** drift-host keeps a log of what it did (never the addresses or titles of what you watch):
`~/Library/Logs/drift/host.log` (macOS), `~/.local/state/drift/log/host.log` (Linux),
`%LOCALAPPDATA%\drift\Logs\host.log` (Windows). Attach it to an [issue](https://github.com/Alex-Fix/drift/issues).

## Uninstalling

- **macOS:** in Terminal, `sudo "/Library/Application Support/drift/uninstall.sh"`
- **Windows:** Settings → Apps → Installed apps → **drift-host** → Uninstall
- **Linux:** `sudo apt remove drift-host` or `sudo dnf remove drift-host`
- **The extension:** right-click the drift icon → **Remove from Chrome** (or your browser's equivalent).

Uninstalling drift-host keeps the keys from pairing your TVs, in case you reinstall. To forget them too, delete
`~/Library/Application Support/drift` (macOS), `~/.local/share/drift` (Linux) or `%LOCALAPPDATA%\drift` (Windows).

## For developers

- From source: see [CONTRIBUTING.md](../CONTRIBUTING.md).
- From PyPI, once drift-host is published there: `uv tool install drift-host`, then
  `drift-host install --extension-id <id>` registers it for your user. (System-wide registration is for the
  installers' packaged drift-host.)

## Languages

The extension follows your browser's language (English, Ukrainian, German, Spanish, French, Polish; otherwise English). The Windows installer follows the system language and offers the same six; the macOS installer shows its welcome and finish pages in the same languages (System Settings → Language & Region). The Linux packages have no screens.
