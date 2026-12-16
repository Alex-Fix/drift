# Installing drift

drift has two parts:

1. **The extension**, in your browser: Chrome, Edge, Brave, Vivaldi or another Chromium browser.
2. **drift-host**, a small companion app that talks to your TV. The browser starts it when drift needs it; it doesn't
   run otherwise.

Install both, then open the drift popup. If drift-host is missing, the popup says so and offers the download.

## 1. The extension

From the Chrome Web Store (the listing is on its way). Until then, build the extension from source (see
[CONTRIBUTING.md](../CONTRIBUTING.md)): in `extension/`, run `npm ci`, then `npm run build`. That writes an unpacked
extension to `extension/dist` with drift's store key, so it has the id drift-host is registered for.

1. Open `chrome://extensions` (or `edge://extensions`, `brave://extensions`), and turn on **Developer mode**.
2. Click **Load unpacked** and choose `extension/dist`.

Don't load the `drift-extension-<version>.zip` from a [release](https://github.com/Alex-Fix/drift/releases) this way.
It has no key, so Chrome gives it a different id that drift-host doesn't accept, and the popup can't reach drift-host.

## 2. drift-host

Download the file for your system from the [latest release](https://github.com/Alex-Fix/drift/releases/latest).

### macOS

Download `…-macos-arm64.pkg`. It's for Macs with Apple Silicon (M1 and later): Apple menu → **About This Mac** shows
"Chip: Apple M…". Intel Macs aren't supported by the installer, because one of the libraries drift-host needs no longer
supports them; developers can still run drift-host from source ([CONTRIBUTING.md](../CONTRIBUTING.md)).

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
- From PyPI, once drift-host is published there: `uv tool install drift-host`, then `drift-host install` registers it
  for your user, for the Chrome Web Store extension and every browser it finds. Add `--extension-id <id>` only for an
  unpacked build with another id. (System-wide registration is for the installers' packaged drift-host.)
