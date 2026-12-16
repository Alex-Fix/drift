# Contributing to drift

Thanks for helping. This page gets you from a fresh checkout to a working drift, and says how the project is kept in
shape.

## Layout

| Folder | What |
|---|---|
| `extension/` | The Manifest V3 extension (TypeScript, esbuild, Vitest): background service worker, popup, content scripts, page remote |
| `host/` | drift-host (Python ≥ 3.12, uv): native messaging, protocol, AirPlay through pyatv, packaging |
| `protocol/fixtures/` | One JSON file per message shape, read by both sides' tests |
| `docs/` | Architecture, protocol, privacy, install guide, designs (`docs/plans/`), store listing |
| `scripts/` | Development and release scripts (bash, run from the repository root) |

## Set up

Requirements: Node 24+, [uv](https://docs.astral.sh/uv/) (it fetches Python), and a Chromium browser.
`scripts/doctor.sh` checks them.

```bash
cd extension && npm ci && npm run build   # then chrome://extensions → Developer mode → Load unpacked → extension/dist
cd host && uv sync
scripts/install-host.sh  # --extension-id <id> is optional: it defaults to the Chrome Web Store id
```

`install-host.sh` registers drift-host from this checkout with every Chromium browser that has a profile on your
machine (`--browser chrome` for one). Reload the extension after changing it; the browser starts a fresh drift-host each
time the extension connects.

## Check your change

```bash
scripts/test.sh   # Vitest + pytest
scripts/lint.sh   # Prettier, ESLint, tsc; ruff, mypy (strict); shellcheck
```

CI runs the host's format, lint, type-check and tests on Linux, macOS and Windows; the extension checks and shellcheck
run on Linux only. CI also builds and smoke-tests the packaged drift-host, and installs, verifies and uninstalls the
.pkg, .exe and .deb on their systems; the .rpm is built but not installed in CI.

Trying things without the browser:

```bash
cd host
uv run drift-host scan                                         # AirPlay receivers on your network
uv run drift-host pair --device <id>                           # pair (the TV shows a PIN)
uv run drift-host stream-url --device <id> <url> --controls    # the TV plays a URL itself
uv run drift-host mirror-file --device <id> clip.mp4           # mirror a pre-encoded clip
uv run drift-host check                                        # every module loads (what packaged builds run)
```

Packaging, on your own system: `scripts/build-host.sh`, then `scripts/build-installer.sh` (output in `artifacts/`).
The installer registers the Chrome Web Store id unless you set `DRIFT_EXTENSION_ID=<id>`.

## Conventions

- **The protocol is shared.** A message change updates `extension/src/protocol.ts`, `host/src/drift_host/protocol.py`,
  `docs/protocol.md` and `protocol/fixtures/` together.
- **The host trusts nothing** a page could influence: every message is validated, only http(s) URLs reach a receiver,
  no shells. See the threat model in `.claude/skills/security/SKILL.md`.
- **Nothing leaves the local network**: no telemetry, no third-party services, no remote fonts.
- **No DRM circumvention**, ever.
- **Visual changes** follow the design language in `.claude/skills/design/SKILL.md` (themes, icons, checking renders).
  If a change shows in the store images, re-render them with `scripts/render-store-assets.sh`.
- TypeScript strict with ESLint `strictTypeChecked`; Python with mypy strict and ruff; 120 columns; tests named as
  sentences.
- New features start with a short design in `docs/plans/` (see the existing ones for the shape).

## Releases

See [docs/release.md](docs/release.md).
