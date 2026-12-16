# AirPlay mirroring of a page's video — design
Status: approved · Date: 2026-11-12

Supersedes the receiver and transport parts of `2026-11-12-drift-v1-design.md` (draft): v1 is mirroring-first.

## Status on 2026-12-16: what was built differently

The design below is kept as written. This list records where today's code differs from it.

- Protocol table and error codes (Protocol changes; Error handling): the table puts a `video` object with `codec`, `width`, `height` and `fps` in `mirror_start`, an `fps` field in `mirror_status`, and one `media` notification with a `track` field. Error handling lists `encoder_unavailable` and `capture_failed` as new codes. The code does not do this. `MESSAGES` in `host/src/drift_host/protocol.py` takes only `device` and an optional `audio` object in `mirror_start`, and `mirror_status` has no `fps`. Media goes as separate `video` and `audio` notifications; the decoder setup rides on keyframes as a `config` field of `video`. `ErrorCode` has neither `encoder_unavailable` nor `capture_failed`.
- Encoding in a worker and a WebSocket fallback (Architecture and data flow; Constraints check; Phase 0 spike notes; Security notes; Implementation steps 6 and 10): the diagram shows `VideoEncoder` in a worker, and native messaging with a WebSocket fallback. The code has no worker and no WebSocket. `Pipeline` in `extension/src/capture/pipeline.ts` runs capture, encoding, base64 and messaging on the calling thread: the page thread on the page path, and the offscreen document in the tab-capture fallback. Media goes only over native messaging; there is no WebSocket in `extension/src` or `host/src`.
- Host modules in `drift_host/mirror/` (Architecture and data flow): the plan lists `session.py`, `video.py`, `audio.py` (AAC to realtime RTP) and `timing.py`. There is no `timing.py`: the shared clock is `mirror/clock.py`, which gives NTP-format timestamps on the clock of pyatv's timing server. `audio.py` takes raw PCM and sends encrypted RTP of uncompressed ALAC, with no AAC. The package also holds `packets.py`, `mp4.py` and `pyatv_control.py`, which the plan does not list.
- Quality ladder caps (Quality ladder): the rungs are said to be capped by the source size and by the TV's `/info` `displays` limits. The code caps by source size only: `fit()` in `extension/src/capture/ladder.ts` never upscales. `LADDER` in the same file is a fixed table whose limits were copied from the Samsung's `/info`; no receiver's `/info` is read at runtime, so another receiver gets the same rungs. The rung order matches the design, and `chooseVideoConfig()` tries a hardware H.264 encoder first, then any encoder.
- Step-down on host drops (Implementation steps, step 9): the design says the pipeline lowers one rung when 15 percent or more of frames are lost in 3 s, counting the host's drops, with a 10 s cooldown. The local encoder queue is judged by `StepDownMonitor` in `extension/src/capture/stepdown.ts` (15 percent, 3 s window, 10 s cooldown). Host drops are not judged by that rule. When a `mirror_status` reports more dropped frames, the background's `onHostEvent()` in `extension/src/background/index.ts` posts `step_down`. `Pipeline.stepDown()` in `pipeline.ts` then steps down at the next frame, at once, unless the cooldown after the previous step-down is still running (`monitor.settling()`).
- Per-session bitrate ceiling (Security notes): the design says a per-session bitrate ceiling bounds the host's memory and CPU. The host has per-chunk size caps (`MAX_VIDEO_CHUNK` and `MAX_AUDIO_CHUNK` in `protocol.py`) but no bitrate limit. What bounds a session is `QUEUE_SIZE` in `host/src/drift_host/mirroring.py` (240 messages). `Mirroring.media()` drops media when that queue is full, so a page can still send as fast as native messaging carries it.
- Content script messages (Constraints check, Untrusted input row; Security notes): the design says media is the only thing a content script may send, and that control stays popup-only. The background in `extension/src/background/index.ts` also accepts the page remote's actions in `onRemote()`, from the frame that shows this tab's remote. The media port also takes stats (`isStats`) and, from the content script, placement updates that it forwards to the offscreen document. Each is gated to the sender's own tab.
- Apple TV and Mac mirroring (Constraints check, Receivers row): the design expects them to work through the same path. `supports_mirroring()` in `host/src/drift_host/airplay.py` reports a receiver as mirrorable only when FairPlay authentication is not required. Apple TVs and Macs therefore scan with `mirror` false, and `open_mirror()` in the same file refuses them with `mirror_unsupported`. The README's "Not supported" row says so.
- Receiver list in the popup (Implementation steps, step 7): the design says only mirror-capable receivers are selectable. `renderDevices()` in `extension/src/popup/popup.ts` gives a receiver with `mirror` false the `unusable` class, but it stays selectable, since it may still stream a URL. `cantSend()` in `extension/src/popup/model.ts` refuses it only when the video would be mirrored.

## Problem

drift must put a web page's video on the owner's Samsung TV (UCU7000 / UE55CU7100, Tizen, AirPlay SDK 3.5,
AirTunes 377.40) over **AirPlay** — AirPlay itself is the point, not just "video on a TV". Live tests showed the TV
pairs (HAP, PIN on screen) but has **no AirPlay URL playback**: `POST /play` → 404, `PUT /setProperty` → 501. Its
`/info` explains why and what's left:

| Capability (`/info`) | Value |
|---|---|
| Feature bits | `Screen` (7) ✓, `Audio` (9) ✓, `HKPairingAndAccessControl` (46) ✓; `Video` (0) ✗, `VideoFairPlay` (2) ✗; `VideoHTTPLiveStreams` (4) ✓ (see Open questions) |
| Display | 1920×1080 native mirroring, max 3840×2160, max 60 fps |
| Codecs | `avc1.64002a` (H.264 High 4.2 → up to 1080p60), `hvc1.2.4.L153.B0` (HEVC Main10 5.1 → 4K60, SDR/HDR10/HLG) |

So the only AirPlay route for video on this TV is **screen mirroring** — which pyatv doesn't implement.

## Goals / Non-goals

Goals
- Mirror one page's `<video>` (picture + audio, not the page) to the Samsung over AirPlay 2 mirroring.
- Near-native quality: HEVC up to 4K60 with a hardware encoder; otherwise degrade gracefully (H.264 1080p60 and
  lower) on every OS — never refuse just because 4K isn't possible.
- Pause/seek/stop from the popup or the page's own player; the TV follows the page. Pairing from the popup.
- Linux, macOS, Windows; any Chromium browser with WebCodecs.

Non-goals (v1)
- DRM content (EME): detected and refused.
- HDR passthrough (v1 sends SDR), whole-screen/desktop mirroring, DLNA, multiple receivers at once.
- AirPlay URL hand-off for Apple receivers — kept as a later, separate item.

## Constraints check

| Constraint | Answer |
|---|---|
| **MV3** | Content script (`scripting`) does `captureStream()` + WebCodecs. Fallback needs an **offscreen document** + `tabCapture` (new permissions, justified by the blank-capture case). An open native port keeps the worker alive for a session. |
| **Untrusted input** | **Conflict, resolved narrowly:** the content script sends media to the host. Control stays popup-only; media is accepted only for a host-issued session id, size- and bitrate-capped, never decoded by the host. Worst case: a hostile page corrupts the stream the user started, for its own tab. |
| **LAN only** | Host → TV direct; nothing leaves the LAN. The optional WebSocket fallback is `127.0.0.1` only, token-gated. |
| **Cross-platform** | Capture and encoding in the browser (same code on all OSes). Only the hardware-encoder ladder differs (Linux Chrome often lacks HEVC encode → H.264 1080p). |
| **Protocol** | New control messages, one event and a media message — all within `"v": 1` (old peers answer `unknown_type`). |
| **Receivers** | Samsung via mirroring (`Screen`), HAP-paired. Apple TV / Mac mirroring expected to work through the same path (untested). |
| **No DRM** | `captureStream()` fails on EME video; `mediaKeys !== null` is refused up front. |
| **Dependencies** | Our own AirPlay 2 mirroring sender in the host (no OSS sender library assumed). pyatv stays for scan/pair. ffmpeg only for making spike test clips, never at runtime. **Unverified:** that HAP-derived keys suffice without FairPlay `fp-setup` → Phase 0. |

## Chosen approach

Browser-side capture and encoding (WebCodecs) of the `<video>` element; encoded chunks relayed through the service
worker to drift-host over native messaging; the host packages them into an AirPlay 2 screen-mirroring session keyed
from the stored HAP pairing. A time-boxed spike proves the receiver side first.

Not chosen: **DLNA** (the TV supports it, but AirPlay is the point); **AirPlay URL hand-off** (the TV has no URL
playback); **whole-tab / whole-screen capture** (user wants only the video; tab capture survives only as the
blank-capture fallback); **host-side ffmpeg encoding** (heavy raw-frame transfer, ffmpeg dependency); **WebSocket
media channel from the start** (a listening port we may not need — kept as a pre-approved fallback).

## Design

### Phase 0 — go/no-go spike (≈ 2 working days, throwaway code in `artifacts/spikes/`)

1. **Handshake:** with the stored HAP credentials, RTSP `SETUP` a screen stream on the Samsung. Go = TV accepts and
   enters mirroring.
2. **Pixels:** stream a pre-encoded H.264 1080p clip. Go = it plays.
3. **4K:** the same in HEVC 2160p60. Go = it plays (else the ceiling is 1080p60, still in scope).
4. **Audio:** AAC test tone alongside, in sync by ear. Go = it plays.
5. **Throughput:** pump 40 Mbit/s of dummy chunks from an extension page through native messaging. Keep native
   messaging if it sustains ≥ 1.5× the 4K60 target bitrate; otherwise use the WebSocket media channel.

If 1 or 2 fails because FairPlay is required: **stop**, record the evidence here, and re-decide (reverse-engineered
FairPlay — legal/maintenance risk; the TV's HLS video path; DLNA). Nothing is built on a guess.

#### Spike log

- **2026-11-12, step 1 (handshake): GO signal.** HAP pair-verify ok; `SETUP` with `isScreenMirroringSession`
  (no `ekey`/`eiv`, no `fp-setup`) → 200 with `eventPort`, `timingPort`, `uiPreloaded`; event channel connects;
  `SETUP` `streams: [{type: 110}]` with **no key** → 200 with a `dataPort`. The session then dropped within 2 s
  (nothing connected to the data port); an immediate second session also dropped. Open: which key/cipher the TV
  expects for the video stream under HAP (step 2), and the idle timeout.
- **2026-11-12, step 2 (pixels): GO.** A 1080p30 H.264 test pattern (`drift H2`) showed on the Samsung over a
  HAP-only mirroring session. What it took (wire format as documented by
  [airmirror](https://github.com/sleechie/airmirror) `docs/PROTOCOL.md`, MIT, checked against the same AirTunes
  377.40; implemented independently in the spike):
  - SETUP 1 adds `updateSessionRequest: false`, `combinedGetInfoWithControlSetup: true`; the stream SETUP adds
    `latencyMs: 90`, `shk` (32 random bytes), `shiv` (16).
  - Data TCP connection opened **before** `RECORD`; heartbeat packet (type 2, option `1e 00`) every 1 s;
    `POST /feedback` every 2 s.
  - Codec packet: avcC record + trailer `02 00 00 00`, unencrypted.
  - Video: AVCC access unit sealed with **ChaCha20-Poly1305**, key = HKDF-SHA512(pair-verify secret,
    salt `DataStream-Salt<streamConnectionID>`, info `DataStream-Output-Encryption-Key`) — pyatv's
    `verifier.encryption_keys(...)`; nonce = 4 zero bytes + LE64 frame counter; AAD = the 128-byte header;
    length field includes the 16-byte tag.
  - Failed first: plaintext (H0) and UxPlay's AES-CTR schedule keyed by `shk` (H1) — the TV entered mirroring but
    showed no picture. AES-CTR is the FairPlay receivers' path only.
  - Still open: TEARDOWN gets no answer (session ends when the connection closes); not yet tried: HEVC/4K (step 3,
    the TV sets feature bit 42 — multi-codec screen — which suggests HEVC is accepted), audio (step 4), native
    messaging throughput (step 5).
- **2026-11-12, step 5 (native-messaging throughput): GO — keep native messaging, drop the WebSocket fallback.**
  Bench extension page → native host (base64 in JSON, host decodes), M1 Pro Mac, Chrome 157:

  | Profile | Delivered | Host latency p50 / p99 / max | JS per frame avg / worst |
  |---|---|---|---|
  | burst 64 KiB × 2000 | 3.4 Gbit/s | 107 / 191 / 193 ms (queueing) | 0.06 ms |
  | burst 1 MiB × 200 | 3.8 Gbit/s | 88 / 160 / 160 ms (queueing) | 1.4 ms |
  | 4K60, 40 Mbit/s + 10× keyframe each second | 46 Mbit/s | 2.5 / 12.3 / 15.0 ms | 0.53 / 6.7 ms |
  | 2×, 80 Mbit/s + 10× keyframe each second | 92 Mbit/s | 3.7 / 21.1 / 24.4 ms | 0.93 / 12.4 ms |
  | 1080p60, 12 Mbit/s | 14 Mbit/s | 1.4 / 5.1 / 6.2 ms | 0.19 / 1.7 ms |

  Consequence: base64 of a 4K keyframe costs up to ~12 ms on the sending thread — encoding and chunking run in a
  **worker**, never on the page's main thread. Not yet measured: the real path's extra hop (content script →
  service worker → host), Linux and Windows; re-check in the soak test.
- **2026-11-12, step 4 (audio): GO — sound plays, in sync by eye and ear.** 30 s session: video (as step 2) plus a
  1 s flash/beep pattern on a **type-96 realtime audio stream** in the same session. What it took (recipe notes:
  [akustikrausch/airplay2-sender-cpp](https://github.com/akustikrausch/airplay2-sender-cpp) README, Apache-2.0;
  implemented independently, reusing pyatv's RTP/sync packet and cipher classes):
  - Stream SETUP `{type: 96, ct: 2, audioFormat: 0x40000, spf: 352, sr: 44100, latencyMin: 11025,
    latencyMax: 88200, controlPort, shk: 32 random bytes, streamConnectionID}` → 200 with `dataPort`, `controlPort`
    (UDP); sent after the video stream SETUP and before `RECORD`.
  - **Uncompressed ALAC** frames (352 stereo 16-bit samples, 1412 B): MSB-first `3b CPE=1 · 4b 0 · 12b 0 · 1b 0 ·
    2b 0 · 1b isNotCompressed=1 · samples · 3b END=7 · byte-align`.
  - RTP header (12 B; `0xE0` marker on the first packet, then `0x60`; RTP time starts at a random offset and wraps
    at 2³²) + payload sealed with ChaCha20-Poly1305 under `shk`, AAD = header bytes 4–12, then the 8-byte nonce.
  - Sync packet (`0xD4`) to the TV's control port once a second mapping RTP time → NTP on the same clock as the
    video timestamps; RTP `now − latency` in the first field.
  - Event channel answered with a **bare** `200 OK` (`Server`, `CSeq` only): pyatv's `EventChannel` adds
    `Content-Length: 0` and `Audio-Latency: 0`, which the notes report makes receivers render silence (not tried
    with pyatv's reply on this TV).
  - No retransmit requests from the TV. Not yet tested: sessions longer than ~30 s (reported event-channel
    keep-alive timeout) — the soak test covers it.
  - **Design consequence:** no audio encoder anywhere — the browser sends raw PCM (resampled to 44.1 kHz stereo
    s16) and the host wraps it in uncompressed ALAC frames (~1.4 Mbit/s).
- **2026-11-12, step 3 (HEVC 4K60): GO — crisp and smooth.** 12 s of 3840×2160@60 HEVC Main, level 5.1, from
  VideoToolbox (hardware), no B-frames, keyframe every second. Nothing in SETUP announces HEVC: the receiver tells
  the codecs apart by the codec packet alone.
  - Codec packet: option bytes `1e 01`, size floats 3840/2160, payload = the MP4 **`hvc1` sample-entry box**
    (VisualSampleEntry, 86 B, then the `hvcC` box; its VPS/SPS/PPS arrays start at payload offset `0x75`, where
    UxPlay's receiver looks for them). **No** `02 00 00 00` trailer (unlike H.264). The spike lifted the box from an
    in-memory MP4 rather than building `hvcC` by hand.
  - Video packets: MP4 samples (4-byte length-prefixed NALs, SEI prefix before the IDR) sealed exactly as for H.264.
  - Caveat: the simple pattern only needed ~1.2 Mbit/s, so this proves decode and display of 4K60, not bandwidth
    (step 5 covers throughput; the soak test will cover real 4K content over the TV's network link).

**Phase 0 result (2026-11-12): GO on all five steps.** No FairPlay; native messaging; H.264 up to 1080p60 and HEVC
up to 4K60; uncompressed-ALAC audio in sync. Implementation starts at step 2.

### User flow

1. Open a page with a video, click drift.
2. Popup lists videos (DRM ones greyed with the reason) and receivers; unpaired ones show **Pair…** (PIN typed in
   the popup).
3. **Mirror to TV** → the popup shows the active quality ("HEVC 4K60 · hardware", "H.264 1080p60 · no HEVC
   encoder").
4. Pause/seek from the popup or the page; the TV follows the page.
5. Tab close, navigation, or **Stop** ends the session; the TV leaves mirroring.

### Architecture and data flow

```
page <video> ── captureStream() ──► worker: VideoEncoder (WebCodecs) + raw PCM audio (44.1 kHz s16)
                                         │ encoded chunks (media channel, one-way, session-gated)
popup ── control (start/stop/pair) ──► service worker ══ native messaging (WS fallback) ══► drift-host
                                                                                              │ mirror/
                                                         Samsung ◄── AirPlay 2 screen stream
                                                         (RTSP SETUP · encrypted video stream · RTP audio · timing)
```

- **Extension:** capture + encode in the content script (raw frames never leave the page process). Fallback when
  `captureStream()` yields blank/muted tracks (cross-origin players): offscreen document + `tabCapture`, cropped to
  the video's on-screen rectangle. The service worker relays chunks and owns the port.
- **Host, new package `drift_host/mirror/`:** `session.py` (RTSP screen-stream SETUP/TEARDOWN, keys from pairing),
  `video.py` (frame + encrypt the video stream), `audio.py` (AAC → realtime RTP), `timing.py` (one clock for A/V).
  `airplay.py` keeps discovery and pairing.

### Quality ladder

Chosen at start via `VideoEncoder.isConfigSupported()`, hardware first:
HEVC 2160p60 → HEVC 1440p60 → H.264 1080p60 → H.264 720p60 → H.264 720p30. Capped by the source's real size (no
upscaling) and the TV's `/info` `displays` limits. If the encoder falls behind (growing queue), step down one rung
mid-stream and tell the popup. Audio: raw PCM from the browser, 44.1 kHz stereo s16, wrapped by the host in
uncompressed ALAC on the type-96 stream (Phase 0 step 4) — no audio encoder.

### Error handling

New codes: `mirror_unsupported` (receiver lacks `Screen`), `encoder_unavailable` (nothing on the ladder works),
`capture_failed` (blank capture and fallback failed), `session_unknown` (media for a session the host didn't issue).
`pairing_required` reuses the existing code and opens the popup's PIN prompt.

## Protocol changes

| Message | Direction | Fields |
|---|---|---|
| `pair_begin` → `ok` | popup → host | `device` |
| `pair_pin` → `ok` | popup → host | `device`, `pin` (4–8 digits) |
| `mirror_start` → `mirror_started` | popup → host | `device`, `video {codec, width, height, fps}`, `audio {format: "pcm_s16", rate: 44100, channels: 2}` → `session` (random, 128-bit) |
| `mirror_stop` → `ok` | popup → host | `session` |
| `mirror_status` (event) | host → popup | `session`, `state`, `codec`, `width`, `height`, `fps`, `dropped` |
| `media` (no response) | content script → host | `session`, `track` (`video`/`audio`), `ts`, `key`, `data` (base64, ≤ 2 MiB decoded) |

All within `"v": 1`; fixtures for each shape and each new rule.

## Security notes

- Media is the **only** thing a content script may send, and only for an active, host-issued session id bound to the
  tab that started it; everything else from a content script is dropped by the service worker.
- The host never parses media payloads (it frames and encrypts opaque bytes); per-chunk size cap and per-session
  bitrate ceiling bound memory and CPU.
- Pairing PIN travels popup → host only; credentials stay in the owner-only file and never reach the extension.
- WebSocket fallback (if chosen): `127.0.0.1`, random port, one-time token passed over native messaging, closed with
  the session.
- DRM refused before capture. Logs: session ids, codecs, sizes — never URLs, titles or media.
- Update the `security` skill with the media-channel exception and the review checklist item for it.

## Testing

- **Host (pytest, no network):** golden-byte tests for SETUP bodies, video framing/encryption (fixed keys and nonces),
  RTP audio packets, timing; a fake TV (asyncio TCP server) for session lifecycle incl. the TV dropping the
  connection.
- **Extension (Vitest):** ladder selection with a fake `isConfigSupported`, chunk framing and limits, session gating;
  fixtures for every new message.
- **Bench:** the spike's throughput measurement kept as `npm run bench:native`.
- **Manual matrix:** Samsung × {YouTube, Vimeo, plain MP4, HLS page} × {Mac HEVC 4K60, Linux H.264 1080p}; A/V sync
  by ear; 30-minute soak for drift and drops.

## Open questions

1. ~~Does the TV accept HAP-keyed mirroring without FairPlay `fp-setup`?~~ Yes (Phase 0, steps 1–2).
2. ~~Does native messaging sustain ≥ 1.5× the 4K60 bitrate?~~ Yes (Phase 0, step 5: 2× held, ~85× burst headroom).
3. ~~Which audio formats does the TV accept on the mirroring path?~~ Uncompressed ALAC on a type-96 stream, in
   sync (Phase 0, step 4). Compressed codecs not needed.
4. The TV sets `VideoHTTPLiveStreams` and reports an HLS-capable web engine: is there a newer AirPlay video path that
   would let it fetch HLS itself at full quality? Research item, not on the v1 path. **The user asked for it
   (2026-11-13): next after step 9 — brainstorm, then a research spike with a go/no-go.**
5. HDR10 passthrough for HDR sources — after v1.

## Implementation steps

Branch `feat/airplay-mirroring`, one commit (or small PR) each:

1. ~~Phase 0 spike; record go/no-go results in this doc.~~ Done 2026-11-12: GO on all five steps (spike log above).
2. ~~Host: `mirror/session.py` — RTSP screen-stream setup/teardown + fake-TV tests.~~ Done 2026-11-12: `mirror/session.py`,
   `mirror/pyatv_control.py`; live check held a session 40 s (past the ~30 s keep-alive) and stopped in 2 s.
3. ~~Host: video framing + encryption with golden tests; `drift-host mirror-file <clip>` plays a pre-encoded
   clip.~~ Done 2026-11-12: `mirror/packets.py`, `video.py`, `clock.py`, `mp4.py`; golden tests against the
   TV-verified spike bytes; live: H.264 1080p30 and HEVC 2160p60 clips played smoothly (HEVC with drift's own `hvc1`
   box, no `btrt`).
   **Known issue:** a new session started ~15 s after the previous one failed to connect (`device_unreachable`);
   after ~1 min it worked. The TV likely keeps the old session until its own timeout because it never answers
   TEARDOWN. Address before the popup flow (step 7): find a teardown it honours, or retry the connection with
   backoff and tell the user it's waiting.
4. ~~Host: audio + timing; the CLI clip plays with sound in sync.~~ Done 2026-11-12: `mirror/audio.py`
   (uncompressed ALAC, ChaCha20-Poly1305 RTP, sync packets, resends from a 2 s backlog), audio stream in
   `MirrorSession(audio=True)`, `mirror-file --audio <wav>`; golden tests against spike bytes and pyatv's cipher;
   live: flash/beep clip in sync on the Samsung.
5. ~~Protocol: new messages on both sides, fixtures, `docs/protocol.md`.~~ Done 2026-11-12, with refinements from
   building the host: separate `video`/`audio` notifications (closed shapes) instead of one `media`; the decoder
   setup (`avcC`/`hvcC`) rides on keyframes as `video.config` instead of a `video` object in `mirror_start` (WebCodecs
   reports it with the first chunk and on changes); `mirror_start.audio` is optional; timestamps are µs on the
   capture clock, anchored to NTP by the host; new codes `mirror_unsupported`, `mirror_failed`, `session_unknown`,
   `pairing_failed` (the extension-side `encoder_unavailable` / `capture_failed` stay local to the extension).
   Host: `mirroring.py` (one session, media in arrival order, drop-until-keyframe), two-step pairing, Screen-feature
   check. Extension → host limit raised to 3 MiB.
   Live: a script in the extension's role streamed the flash/beep clip over real native messaging (`video`/`audio`
   notifications) to the Samsung — smooth, in sync, 0 frames dropped.
6. ~~Extension: capture + WebCodecs encoding + quality ladder in the content script; media channel.~~ Done
   2026-11-13. **Decision (user, 2026-11-13): base64 + messaging run on the page thread, measured** — a content
   script can't start an extension worker (cross-origin), blob workers fail on strict-CSP sites, and
   `chrome.runtime` messaging serialises on the page thread anyway; capture and encoding stay in the browser's media
   threads. A blob worker gets added only if pages visibly stutter. Pieces: `capture/` (ladder, clock, PCM, base64),
   `content/capture.ts` (captureStream → MediaStreamTrackProcessor → VideoEncoder; audio through a 44.1 kHz
   AudioContext so the browser resamples), media port → background (`MirrorSessions` accepts media only from the
   session's tab) → `notify`. Live on the Samsung from a local test page: 1080p30 H.264 + audio, 54 s, picture and
   sound in sync, the page's player smooth. Not yet measured: 4K keyframes on the page thread (soak test, step 9).
   Found: the popup offers receivers that can't mirror (the MacBook → `mirror_unsupported`); step 7 should mark
   them.
7. ~~Popup: mirror flow, pairing UI, status.~~ Done 2026-11-13. Popup: receiver list (only mirror-capable ones
   selectable, unpaired ones get **Pair…** with an inline PIN form; last choice remembered via the `storage`
   permission), Mirror per video, a "Mirroring to …" panel with quality, sound and measured page cost, plain-language
   errors (`popup/model.ts`, unit-tested). Protocol: `devices` entries gain optional `mirror` and `paired`.
   **Known issue resolved:** a live experiment showed the Samsung answers a stream TEARDOWN (`streams: [{type: 110}]`)
   but not the session TEARDOWN, and still needs ~10-17 s before it accepts a new session; drift now tears down the
   stream first and `mirror_start` retries an unreachable receiver for up to 30 s (never a refusal), with the popup
   explaining the wait. Live: paired from the popup with the TV's PIN, mirrored, stopped and mirrored again. Not seen
   live: the retry path itself (the restart came after the TV had released the session); covered by tests.
8. ~~Tab-capture fallback (offscreen document) for blank `captureStream()`.~~ Done 2026-11-13. `captureStream()`
   throws for cross-origin media without CORS → the background starts the host session, then
   `tabCapture.getMediaStreamId` (after `mirror_start`: stream ids are short-lived) → offscreen document
   (`getUserMedia` on the tab) → shared `capture/pipeline.ts` with a per-frame crop; the page script only reports the
   video's placement. DRM never falls back. New permissions: `tabCapture`, `offscreen`. Encoding in the fallback runs
   off the page thread.
   Live findings (Samsung, cross-origin test page):
   - Tab capture keeps the tab's aspect ratio inside the requested frame (black bars), so page → frame coordinates use
     one uniform scale plus a centring offset; with per-axis scales the crop slid onto the page (pink outline seen).
   - A partly visible video would change the frame size every scroll step; the encoder needs a stable size, so the
     receiver now holds the last full frame until the video is fully visible (`cropRect` → null). Real size changes
     (fullscreen, resize, adaptive-stream resolution switches in the page path) reconfigure the encoder once the size
     has held for 10 frames (`FrameSizer`); frames bigger than the rung allows are scaled explicitly.
   - **Decision (user, 2026-11-13): sound plays on the receiver only**, like AirPlay. Tab capture leaves the tab
     muted; the page path mutes the element while mirroring and restores it — verified that `captureStream()` keeps
     capturing a muted element's sound.
   - Limitation: tab capture records everything drawn in the video's box, so overlays (native controls until they
     fade, a site's custom controls, captions) reach the receiver.
9. ~~Mid-stream step-down, 30-minute soak, README.~~ Done 2026-11-13. Step-down (`capture/stepdown.ts`): the
   pipeline lowers one rung when ≥ 15 % of frames are lost in 3 s (its own encoder queue, or the host's drops, which
   the host now reports while they happen), with a 10 s cooldown; no stepping back up in v1. The host logs a stats
   line every 30 s. README and architecture rewritten.
   **Soak (Samsung, a real 4K YouTube video, page path), 2026-11-13, ~36 min:** HEVC 2560×1440 @ 60 fps for ~5 min,
   then 3840×2160 @ 30 fps for 31.5 min (the resolution switch reconfigured the encoder live); 7–20 Mbit/s; **0
   frames dropped**; host queue peak 18/240; audio steady at 10 chunks/s; the user saw picture and sound stay in sync
   and the page play properly. Not exercised live: the step-down itself (nothing struggled; covered by tests); the
   page-thread cost per frame at 4K wasn't read from the popup (no stutter observed).
   Also seen live (step 7 leftover): the retry while the TV releases a previous session (18:54, "retrying in 3 s",
   then started).
10. ~~Localhost WebSocket media channel~~ — not needed (Phase 0 step 5: native messaging sustains 2× the 4K60 target).
