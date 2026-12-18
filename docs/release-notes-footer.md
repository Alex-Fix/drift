
---

### Install

1. **The extension:** from the [Chrome Web Store](https://chromewebstore.google.com/search/drift), in Chrome, Edge,
   Brave, Vivaldi or another Chromium browser.
2. **drift-host**, the companion app, for your system (below): the `.pkg` for macOS (Apple Silicon: `macos-arm64`, Intel: `macos-x86_64`), the `-setup.exe` for Windows, the `.deb` or `.rpm` for Linux. Step-by-step help, including
   what to click when your system warns about an unsigned installer:
   [docs/install.md](https://github.com/Alex-Fix/drift/blob/main/docs/install.md).

**Testing a pre-release?** Unzip `drift-extension-<version>-unpacked.zip`, open `chrome://extensions`, turn on
Developer mode, choose **Load unpacked** and pick the unzipped folder. (It carries the extension's development key, so
its id matches the one drift-host registers for; the plain `drift-extension-<version>.zip` is the Chrome Web Store
upload and can't be loaded unpacked.)

Check a download against `SHA256SUMS`; every file also has a build-provenance attestation
(`gh attestation verify <file> --repo Alex-Fix/drift`).
