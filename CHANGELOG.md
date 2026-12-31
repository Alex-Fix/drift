# Changelog

All notable changes to drift. The extension and the host share one version
([semantic versioning](https://semver.org/)); the format follows [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Fixed
- **Android TV and Chromecast:** TVs of models the Cast library doesn't list are now found, and searching again or
  connecting after a search no longer fails.
- **Pages served over http** no longer show every video as DRM-protected.
- **Mirroring:** the sound no longer runs ahead of the picture by the video encoder's start-up time, and players that
  unmute themselves (YouTube) stay muted on the computer.

### Added
- When no TV is found on a Mac, the popup points to the Local Network permission.
- **Chrome Web Store.** drift is now listed in the [Chrome Web Store](https://chromewebstore.google.com/detail/drift/oggklijkemjdmchnglnfodcbicpjcmdn); the install instructions in the README and `docs/install.md` point there.
- **Languages.** The popup, the remote on the page and the extension's name and description are now in English,
  Ukrainian, German, Spanish, French and Polish, following the browser's language (other languages show English).
  The Windows and macOS installers speak the same languages. No new permissions, no network. See [docs/plans/2026-12-19-localisation-design.md](docs/plans/2026-12-19-localisation-design.md).

## [1.1.0-beta.1] — 2026-12-18

A beta for testers. Android TV and Chromecast support has only been tested against a fake receiver so far: please try
it on a real device ([docs/android-tv-testing.md](docs/android-tv-testing.md)).

### Added
- **macOS installer for Intel Macs** (`drift-host-<version>-macos-x86_64.pkg`), built and install-tested on GitHub's
  Intel runner next to the Apple Silicon one. It bundles cryptography 48.x, the last release with Intel wheels.
- **Android TV, Chromecast and Google TV (preview).** drift finds Google Cast receivers next to AirPlay TVs and plays
  plain MP4 and HLS videos on them (Play on TV: pause, seek, ±10 s, position and length). No pairing needed. See
  [docs/android-tv-testing.md](docs/android-tv-testing.md).
- **Mirroring to Android TV, Chromecast and Google TV (preview).** Pages whose video has no plain address, and videos
  the TV refuses, are mirrored through a live HLS stream that drift-host serves to the TV only. The delay is a few
  seconds and there is no seeking. The extension encodes H.264 (at most 1080p30) and AAC for these TVs; where the
  browser can't encode AAC there is no sound. The mirroring fallback now also covers Cast TVs. Protocol: `mirror_start`
  accepts `audio.format: "aac"` (additive, no version change). See
  [docs/plans/2026-12-18-cast-mirroring-design.md](docs/plans/2026-12-18-cast-mirroring-design.md).

## [1.0.0] — 2026-12-05

The first stable release: 1.0.0-rc.2, unchanged.

### Added
- **Send to TV**: one button picks the best way to get a page's video onto an AirPlay 2 TV.
- **Play on TV**: when the video has an http(s) MP4/MOV or HLS address, the TV fetches and plays it itself, in full
  quality (AirPlay 2 playback queue). Pause, seek, ±10 s, replay after the end, and live position, length and
  buffer.
- **Mirroring** for everything else: the page's video encoded with the browser's hardware encoder (HEVC up to 4K60,
  H.264 up to 1080p60) with sound on the TV only; tab capture cropped to the video when the page doesn't allow
  capturing it directly; quality steps down by itself when the computer or network can't keep up.
- **Automatic fallback** to mirroring when the TV can't play a video's address.
- **Popup** with three themes (Midnight Glass, Daylight, Neon Cinema; follows the system by default), receiver and
  video cards, a now-playing card with a seekable progress bar, and Stats for nerds (position and buffer when
  streaming; quality, a bitrate graph, drops and page cost when mirroring).
- **A remote on the web page** over the video (docked below it in tab capture, so the TV never shows it):
  play/pause, ±10 s, seeking, and Bring back, which continues on the page where the TV was.
- **Pairing** with AirPlay receivers from the popup (PIN shown on the TV).
- **Icons** ("Holo frame").
- **Installers for drift-host:** a `.pkg` for macOS (Apple Silicon), a per-user setup `.exe` for Windows, `.deb` and
  `.rpm` packages for Linux. They register drift-host with Chrome, Chromium, Edge, Brave and Vivaldi for the Chrome
  Web Store extension only.
- **A companion-app card** in the popup when drift-host is missing or too old, with a download for your system.
- `drift-host` developer commands: `scan`, `pair`, `mirror-file`, `stream-url`, `check`, `install`/`uninstall`
  (`--system` for every user), `--version`.

### Security
- DRM-protected video is never captured or sent. Nothing leaves the local network: no accounts, no telemetry.
- The host validates every message; only http(s) URLs reach a receiver; pairing credentials are stored owner-only.
- Release files come with SHA-256 checksums and build-provenance attestations.

### Known limitations
- macOS installers are for Apple Silicon only: `cryptography` no longer publishes packages for Intel Macs.
- The installers aren't signed yet; [docs/install.md](docs/install.md) shows what to click.

## [1.0.0-rc.2] — 2026-12-05

### Fixed
- The installers registered drift-host for a test extension id instead of the Chrome Web Store extension, so the
  extension reported drift-host as missing.

## [1.0.0-rc.1] — 2026-12-04

The first public release candidate.

### Added
- **Send to TV**: one button picks the best way to get a page's video onto an AirPlay 2 TV.
- **Play on TV**: when the video has an http(s) MP4/MOV or HLS address, the TV fetches and plays it itself, in full
  quality (AirPlay 2 playback queue). Pause, seek, ±10 s, replay after the end, and live position, length and
  buffer.
- **Mirroring** for everything else: the page's video encoded with the browser's hardware encoder (HEVC up to 4K60,
  H.264 up to 1080p60) with sound on the TV only; tab capture cropped to the video when the page doesn't allow
  capturing it directly; quality steps down by itself when the computer or network can't keep up.
- **Automatic fallback** to mirroring when the TV can't play a video's address.
- **Popup** with three themes (Midnight Glass, Daylight, Neon Cinema; follows the system by default), receiver and
  video cards, a now-playing card with a seekable progress bar, and Stats for nerds (position and buffer when
  streaming; quality, a bitrate graph, drops and page cost when mirroring).
- **A remote on the web page** over the video (docked below it in tab capture, so the TV never shows it):
  play/pause, ±10 s, seeking, and Bring back, which continues on the page where the TV was.
- **Pairing** with AirPlay receivers from the popup (PIN shown on the TV).
- **Icons** ("Holo frame").
- **Installers for drift-host:** a `.pkg` for macOS (Apple Silicon), a per-user setup `.exe` for Windows, `.deb` and
  `.rpm` packages for Linux. They register drift-host with Chrome, Chromium, Edge, Brave and Vivaldi for the Chrome
  Web Store extension only.
- **A companion-app card** in the popup when drift-host is missing or too old, with a download for your system.
- `drift-host` developer commands: `scan`, `pair`, `mirror-file`, `stream-url`, `check`, `install`/`uninstall`
  (`--system` for every user), `--version`.

### Security
- DRM-protected video is never captured or sent. Nothing leaves the local network: no accounts, no telemetry.
- The host validates every message; only http(s) URLs reach a receiver; pairing credentials are stored owner-only.
- Release files come with SHA-256 checksums and build-provenance attestations.

### Known limitations
- macOS installers are for Apple Silicon only: `cryptography` no longer publishes packages for Intel Macs.
- The installers aren't signed yet; [docs/install.md](docs/install.md) shows what to click.

[Unreleased]: https://github.com/Alex-Fix/drift/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/Alex-Fix/drift/compare/v1.0.0-rc.2...v1.0.0
[1.0.0-rc.2]: https://github.com/Alex-Fix/drift/compare/v1.0.0-rc.1...v1.0.0-rc.2
[1.0.0-rc.1]: https://github.com/Alex-Fix/drift/releases/tag/v1.0.0-rc.1
