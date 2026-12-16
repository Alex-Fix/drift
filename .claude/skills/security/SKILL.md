---
name: security
description: drift security guidance — threat model for a browser extension plus a native host that hands page videos to AirPlay receivers on the LAN (hostile pages, LAN neighbours, malicious receivers), rules for message validation, URL handling, any future relay, cookies and pairing credentials, extension permissions and CSP, logging, dependencies, and a review checklist. Use when reviewing changes for security, adding messages or permissions, touching URL handling, the file server, any subprocess, pairing/credential storage, native-host install, before releases, or when the user asks "is this secure?".
---

# Security

The extension reads pages the user visits; the host is a local process that talks to the LAN, hands a page's video URL
to the receiver (which fetches it itself); it runs no relay. A hostile page must not be able to turn either into a tool against the user or their network.

## Threat model

| Asset | Why it matters |
|---|---|
| The user's machine (files, processes) | The host runs as the user; `file:` URLs, path arguments or a shell would expose it. |
| Session cookies / auth headers of sites | The host sends none today (the receiver fetches the URL without them); a future relay that forwarded them would hold them, and leaking them hands over the user's accounts. |
| The LAN (routers, NAS, admin UIs) | The receiver fetches whatever URL it is given, so a page can point it at a LAN address; a host that fetched URLs itself would be an SSRF proxy into the LAN. |
| Pairing credentials for receivers | Let anyone on the LAN control the user's Apple TV. |
| Browsing activity | Which videos the user watches: never logged in bulk, never sent anywhere. |

| Adversary | Can | Mitigation |
|---|---|---|
| **Hostile page** | Control `<video>` URLs, titles, DOM; message the extension | Content scripts never talk to the host; `findCandidates` lists only `http(s)` URLs and caps lengths; host validates every message and takes `http(s)` URLs only; no shell |
| **Compromised/buggy host or extension** | Send malformed messages | Both sides validate every message against the protocol (`parse`) |
| **LAN neighbour** | Impersonate a receiver via mDNS | The host runs no relay; pairing pins the receiver identity; a future relay would bind to one interface under random-token paths |
| **Supply chain** | Malicious npm/PyPI update | Lockfiles (`package-lock.json`, `uv.lock`), Dependabot with cooldown, `npm audit`, no runtime npm deps |

Out of scope (document, don't hide): a malicious receiver seeing what it's asked to play; other software on the
same machine (it can talk to the host the same way the browser does).

## Rules

### Extension
- Only extension pages (popup, offscreen) send **requests** to the background, checked by `sender` (id, no tab,
  extension URL). `externally_connectable` never reaches the host.
- **One exception: media.** Capture runs in the page, so the content script may send `video`/`audio` notifications —
  only for the active session id, bound to the tab that started it. The host accepts media only for
  the session it issued, caps chunk sizes, never parses payloads beyond framing them, and answers a wrong session
  with one rate-limited `session_unknown`. Worst case: a hostile page corrupts the stream the user started from that
  tab. The same media port also takes `stats` (capture numbers for the popup, never sent to the host) and `placement`
  (the tab-capture crop, relayed only to the offscreen document of that tab).
- **Second exception: the page remote** (`content/overlay.ts`). Its clicks reach the background as exactly
  `{ kind: "drift-overlay-action", action }` with `toggle` / `back` / `forward` / `bring_back`, or `{ kind, action: "seek", position }`
  with a position in seconds (0 to 10,000,000), accepted only from the frame the background put this tab's remote in (`background/overlay.ts`). The remote is a closed shadow root, built
  with DOM APIs, and counts only trusted clicks. Worst case: a hostile page in that frame pauses, seeks or brings back
  the video the user sent from it.
- Page-derived strings are text: `textContent`, never `innerHTML`. CSP stays `script-src 'self'`.
- Permissions: `activeTab` + `scripting` over broad host permissions; anything new is optional where possible and
  justified in the PR.
  Current set: `activeTab`, `scripting`, `nativeMessaging`, `storage` (the last chosen receiver's id, the theme and
  whether Stats for nerds is open, in `chrome.storage.local`: conveniences, nothing sensitive), `tabCapture` +
  `offscreen` (the fallback: captures only the tab the user mirrors, only after they click Send to TV, cropped to the
  video, and never for DRM video).
- The popup shows a page's poster as a thumbnail: http(s) only, loaded with no referrer. It is the same image the page
  itself loads.

### Host
- Every message goes through `protocol.parse` before use; unknown fields/types/versions are errors. Frames over the
  limit end the session before they're read.
- URLs: `http`/`https` with a host only (`protocol.py`). The host never fetches a URL itself: the receiver does. If a
  host fetch is ever added (a relay), resolve the name and refuse loopback, link-local and the receiver's own address
  unless the page itself was served from there.
- **Play on TV**: the host never fetches the URL; the TV does. A hostile page could make the TV request a LAN
  address, as with any AirPlay sender: accepted and documented, since only the user's click on Send to TV starts it.
  Messages from the TV's event channel are decoded only when they are binary plists of at most 256 KiB; answers are
  matched by `messageID`, anything else is ignored.
- Never `shell=True`, `os.system` or string commands. The host runs no subprocess and no ffmpeg today. If one is ever
  added, it uses `asyncio.create_subprocess_exec` with an argument list, and ffmpeg's input is restricted with
  `-protocol_whitelist`.
- stdout is the message channel: nothing else writes to it. Logs go to the user log dir, contain codes, device ids
  and hostnames — never full URLs (they carry tokens), cookies, headers or titles.
- Error messages to the extension are constant per code.

### Relay (only if one is ever added; none exists today)
- Binds to the interface on the receiver's subnet (not `0.0.0.0`), random port, paths prefixed by a 128-bit random
  token per session; stops when the session ends or the host exits.
- Cookies/headers forwarded from the page are kept in memory for that session only and sent only to the origin they
  came from.

### Packaging and releases
- Installers put drift-host where only root (macOS, Linux) or the user (Windows, per-user) can write, register it for
  exactly one extension id, change no `PATH`, and remove everything on uninstall. `host/packaging/verify_install.py`
  checks it in CI for the `.deb`, `.pkg` and Windows installers (the `.rpm` is built and shipped but not install-tested in CI): keep it passing, and extend it when an installer gains a file.
- GitHub Actions pinned to commit SHAs; build tools pinned (nfpm, Inno Setup, PyInstaller, pip-audit). Never put
  `${{ }}` inside a `run:` script: pass values through `env:` (they may come from files a PR can edit).
- CI runs `npm audit --audit-level=high` and `pip-audit` on the locked runtime dependencies; a new advisory blocks
  until fixed or explained here.
- Releases carry `SHA256SUMS` and build-provenance attestations; PyPI publishing uses trusted publishing (no stored
  token); signing secrets live only in the release job's environment.

### Credentials and install
- Pairing credentials: user data dir, file mode 0600 (ACL'd to the user on Windows), never logged.
- The native-host manifest lists only the drift extension id in `allowed_origins`; the launcher path is absolute.

## Review checklist
- [ ] New/changed message: validated on both sides, fixture added, limits defined?
- [ ] Media path: can anything but the session's own tab send media, or can a content script send anything but media,
      stats, placement and the remote's actions (from the remote's own frame)?
- [ ] Can a page-controlled value reach a filesystem path, a command line, or a URL the host fetches without checks?
- [ ] Any new extension permission or host-permission pattern — justified, optional if possible?
- [ ] `innerHTML`, `eval`, `new Function` or remote code anywhere? → reject.
- [ ] Logs/errors free of URLs, cookies, headers, titles?
- [ ] Any future relay: interface-bound, token-scoped, stopped with the session, no open proxy?
- [ ] Credentials stored with restrictive permissions, never sent to the extension?
- [ ] New dependency: free/OSS, lockfile updated, `npm audit` / Dependabot clean?
- [ ] Workflow change: actions SHA-pinned, no `${{ }}` in `run:`, least permissions per job?
- [ ] Installer change: `verify_install.py` still covers every file and registration it creates?
