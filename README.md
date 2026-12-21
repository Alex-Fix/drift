<p align="center"><img src="extension/src/icons/icon-128.png" width="96" height="96" alt=""></p>

<h1 align="center">drift</h1>

<p align="center">Send the video you're watching in your browser to your AirPlay TV, Chromecast or Android TV.<br>
Chrome, Edge, Brave and other Chromium browsers · macOS, Windows and Linux</p>

<p align="center"><a href="https://chromewebstore.google.com/detail/drift/oggklijkemjdmchnglnfodcbicpjcmdn"><b>Get drift from the Chrome Web Store</b></a></p>

![drift's popup: pick a TV and a video on the page, then Send to TV](docs/store/screenshot-1-send.png)

## What it does

Press **Send to TV** and drift picks the best way to get the video there:

- **Play on TV.** When a video has a plain address (MP4 or HLS), your TV fetches and plays it itself, in full quality.
  Your computer only sends commands, so it stays free while you watch.
- **Mirroring** for everything else, YouTube included. drift encodes the page's video with your computer's graphics
  hardware, up to 4K at 60 frames per second, with the sound on the TV. If the TV can't play a video's address, drift
  switches to mirroring by itself.

While the video is on the TV, **a remote sits on the page**: pause, seek, skip 10 seconds, or **Bring back** to
continue on the page where the TV was. The popup shows what's playing, with **Stats for nerds** if you're curious, in
three themes: Midnight Glass and Daylight follow your system, and Neon Cinema is there when you want it.

| ![The TV streams the video itself](docs/store/screenshot-2-stream.png) | ![A remote right on the page](docs/store/screenshot-3-remote.png) |
|---|---|
| ![Mirroring, with Stats for nerds](docs/store/screenshot-4-mirror.png) | ![Three themes](docs/store/screenshot-5-themes.png) |

## Install

drift comes in two parts: the browser extension, and **drift-host**, a small companion app that talks to your TV.

1. **The extension** from the [Chrome Web Store](https://chromewebstore.google.com/detail/drift/oggklijkemjdmchnglnfodcbicpjcmdn). It also works in Edge, Brave and other Chromium browsers. To
   try a beta that is not in the store yet, take `drift-extension-<version>-unpacked.zip` from a
   [release](https://github.com/Alex-Fix/drift/releases) (unzip it, then on `chrome://extensions` turn on Developer
   mode and choose **Load unpacked**).
2. **drift-host** from the [latest release](https://github.com/Alex-Fix/drift/releases/latest):

   | Your system | Download |
   |---|---|
   | macOS, Apple Silicon (M1 and later) | `drift-host-<version>-macos-arm64.pkg` |
   | macOS, Intel | `drift-host-<version>-macos-x86_64.pkg` |
   | Windows | `drift-host-<version>-windows-x64-setup.exe` |
   | Linux (Debian, Ubuntu, …) | `drift-host_<version>_amd64.deb` |
   | Linux (Fedora, openSUSE, …) | `drift-host-<version>-1.x86_64.rpm` |

   The drift popup also offers the right download the first time, if drift-host is missing. The installers aren't
   signed yet, so your system will ask you to confirm once: [what to click](docs/install.md).

## Use it

1. Play a video in a tab and click the drift icon.
2. Pick your TV under **Your screens**. The first time, click **Pair…** and type the PIN your TV shows.
3. Pick the video under **On this page**. Its badge tells you how it will go (*Full quality · TV streams it* or
   *Mirrored from this tab*). Then click **Send to TV**.
4. Use the popup or the remote on the page. **Bring back** stops it on the TV and continues on the page.

After one session ends, a TV can take up to 20 seconds before it accepts the next; drift waits and retries by itself.

## What works

| | |
|---|---|
| **TVs** | AirPlay 2 TVs that pair with a PIN. Tested on a Samsung (UCU7000 / UE55CU7100). |
| **Android TV, Chromecast, Google TV** | *Preview.* Plain MP4 and HLS videos ("Play on TV") and mirroring (a live stream with a delay of a few seconds, no seeking, H.264 and AAC), no pairing. Not yet tested on real devices: [how to test it](docs/android-tv-testing.md). |
| **Languages** | English, Ukrainian (українська), German, Spanish, French and Polish, chosen from your browser's language (other languages show English). Adding one: [docs/plans/2026-12-19-localisation-design.md](docs/plans/2026-12-19-localisation-design.md). |
| **Macs** | Apple Silicon and Intel, each with its own installer. The Intel build uses an older release of one library (cryptography 48.x), because newer ones have no Intel wheels. |
| **Not supported** | Apple TV, Macs and other receivers that require Apple's FairPlay (shown as "can't mirror"). |
| **Never sent** | Videos protected by DRM (Netflix, Disney+ and similar). |
| **Mirrored, not streamed** | Players without a plain video address (YouTube and most streaming sites), and videos that need your login. Some MP4 files a TV refuses; drift notices within seconds and mirrors them instead. |
| **One at a time** | Sending another video replaces the current one. |

When a page doesn't allow capturing its video directly, drift captures the tab, cropped to the video: anything drawn
over the video (the player's controls until they fade, captions) shows on the TV too.

## Private by design

drift has no accounts, no servers and no analytics. It talks only to devices on your local network, and only when you
press Send to TV. [What drift does with data](docs/privacy.md).

## More

- [Install guide](docs/install.md): every system, the unsigned-installer prompts, troubleshooting, uninstalling.
- [How it works](docs/architecture.md) and [the messages between extension and host](docs/protocol.md).
- [Contributing](CONTRIBUTING.md): building from source, tests, conventions.
- [Changelog](CHANGELOG.md).

The AirPlay playback recipe follows [airkast](https://github.com/aivanyuk/airkast) (Apache-2.0). AirPlay is a trademark
of Apple Inc.; drift is not affiliated with or endorsed by Apple.

## License

[MIT](LICENSE)
