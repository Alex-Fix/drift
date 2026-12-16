# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Drift streams the video playing in a Chromium-based browser (Chrome, Edge, Brave, Vivaldi, Arc…) to an AirPlay
receiver (Apple TV, AirPlay-capable TVs and speakers) from Linux, macOS and Windows. How it works today: `docs/architecture.md` — read it before changing behaviour or the protocol. The dated designs in
`docs/plans/` (AirPlay mirroring, Play on TV, release 1.0) record why. `docs/plans/2026-11-12-drift-v1-design.md` is a
draft that is superseded in part; don't treat it as the current design.

- **Extension** (`extension/`, Manifest V3, TypeScript): finds the videos on a page (the http(s) addresses of its
  `<video>` and `<source>` elements), shows receivers in the popup and sends commands to the host. No AirPlay code lives
  here.
- **Host** (`host/`, Python, `drift-host`): a native-messaging host started by the browser. Discovers receivers
  (mDNS), pairs, and drives AirPlay through `pyatv`. An HLS or MP4/MOV URL is played by the receiver itself (Play on
  TV, `playback.py`); every other video is mirrored: the browser encodes it, and the host frames and encrypts it
  (`mirroring.py`, `mirror/`).
- **Protocol:** versioned JSON messages (`"v"`) over Chrome native messaging (`docs/protocol.md`); every message
  shape has a fixture in `protocol/fixtures/` that both sides' tests read.

Everything the host receives is untrusted (a page can influence what the extension sends) — see the `security` skill.

## Layout (target — create code here, don't invent new top-level dirs)

```
extension/                     MV3 extension (npm): src/{background,content,popup}/, src/protocol.ts, test/ (Vitest)
  src/manifest.json            copied to dist/ by build.mjs (esbuild); dist/ is what "Load unpacked" points at
host/                          Python package drift_host (uv): src/drift_host/, tests/ (pytest)
  src/drift_host/
    __main__.py                python -m drift_host: runs cli.main
    app.py                     dispatch loop: framed messages in, answers out
    cli.py                     entry point: browser start and developer commands
    messaging.py               native-messaging framing (length-prefixed JSON)
    protocol.py                protocol v1 message validation
    mirroring.py               extension mirroring messages (one session at a time)
    streaming.py               extension stream messages (URL playback sessions)
    playback.py                AirPlay 2 URL playback (the receiver fetches the URL)
    airplay.py                 AirPlay receivers: scan, pair, connect (pyatv adapter)
    retry.py                   retries an unreachable receiver
    install.py                 native-host manifests per OS and browser
    mirror/                    AirPlay 2 screen mirroring: session.py (lifecycle), pyatv_control.py (pyatv),
                               video.py, audio.py, packets.py (data channel), mp4.py (mirror-file clips), clock.py
protocol/fixtures/             one JSON file per message shape, read by extension and host tests
scripts/                       dev scripts (bash, run from repo root)
docs/                          architecture.md, protocol.md; plans/ = approved designs (`brainstorming` skill)
artifacts/                     gitignored: builds, packed extension, logs, local repro runs
```

## Commands

All scripts run from the repo root.

- `scripts/doctor.sh` — check the toolchain (node, npm, uv, Python ≥ 3.12)
- `scripts/test.sh [--extension|--host]` — Vitest + pytest
- `scripts/lint.sh [--extension|--host]` — Prettier, ESLint, `tsc`; ruff format/check, mypy (strict); shellcheck
- `scripts/install-host.sh [--extension-id <id>] [--browser chrome|chromium|edge|brave|vivaldi|all]` — register the
  native-messaging host for the local browser (macOS/Linux; on Windows: `uv run drift-host install …` from `host/`).
  `--extension-id` defaults to the Chrome Web Store id, which development builds carry too.
- Extension (`cd extension`): `npm ci`, `npm run build` (→ `extension/dist`, load unpacked), `npm run watch`,
  `npm run check` (format, lint, typecheck, test, build)
- Host (`cd host`): `uv sync`, `uv run pytest`, `uv run drift-host scan` (list receivers without the browser)

## Rules

1. **The protocol is shared.** Any message change updates `extension/src/protocol.ts`,
   `host/src/drift_host/protocol.py`, `docs/protocol.md` and `protocol/fixtures/` in the same change. Breaking changes
   bump `"v"` and need explicit approval and a design-doc update. See the `protocol` skill.
2. **The host trusts nothing.** It validates every message (types, sizes, URL schemes: `http`/`https` only, never
   `file:` or local paths), never runs a shell, and only talks to receivers the user picked.
3. **Stay on the LAN, stay quiet.** No telemetry, no cloud services, no third-party servers. The host runs no relay. If a relay is ever added, it binds to the interface facing the receiver, serves only the
   session's own random-token paths, and stops with the session.
4. **No DRM circumvention.** Widevine/PlayReady-protected streams are reported as unsupported, never captured or
   decrypted.
5. **Least privilege.** New extension permissions or host-permission patterns need a reason in the PR; prefer
   `activeTab` and optional permissions. Free/open-source dependencies only.
6. **Cross-platform by default.** Linux, macOS and Windows; paths via `pathlib`/`platformdirs`, no POSIX-only calls
   without a Windows branch. CI runs the host tests on all three.

## Conventions

- TypeScript (`extension/`): strict + `noUncheckedIndexedAccess` + `exactOptionalPropertyTypes`, ESLint
  `strictTypeChecked` + `stylisticTypeChecked`, Prettier (120 columns), Vitest. No runtime dependencies unless
  approved; no `eval`/`new Function`/remote code (MV3 forbids it anyway). Details: `extension` skill.
- Python (`host/`): ≥ 3.12, `uv`, src layout, asyncio throughout, full type hints (mypy strict), ruff (format + lint,
  120 columns), pytest + pytest-asyncio. `pyatv` is imported in `airplay.py`, `mirror/pyatv_control.py` and in `cli.py`'s `check` command;
  tests never touch the network. Logs go to
  a file in the user log dir — **never stdout** (stdout is the native-messaging channel). Details: `host` skill.
- Tests: names read as sentences (`test_oversized_message_is_rejected`, `it("rejects an unknown version")`).
- Design new features with the `brainstorming` skill first; designs land in `docs/plans/YYYY-MM-DD-<topic>-design.md`.

## Skills in this repo

- `brainstorming` — turn an idea into an approved design doc in `docs/plans/` before coding
- `design` — drift's visual language: themes and tokens, components, page remote, icon rules, verifying visuals
- `security` — threat model (hostile pages, LAN), host/extension hardening, review checklist
- `protocol` — how to add or change a native-messaging message end to end
- `extension` — MV3 extension conventions and scaffolding
- `host` — Python host conventions, pyatv/ffmpeg notes, native-host registration per OS and browser
