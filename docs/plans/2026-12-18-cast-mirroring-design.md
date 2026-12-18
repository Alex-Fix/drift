# Mirroring to Android TV / Chromecast (design)

Status: implemented in 1.1.0-beta.2 (preview). Follows [the Android TV design](2026-12-18-android-tv-design.md).

## Problem

Google Cast has no public sender library for screen mirroring, so a Cast receiver can only play an address it fetches
itself. A page whose video has no plain address (YouTube, blob players, DRM-free MSE) couldn't be sent to a Cast TV,
and neither could a video the TV refuses. AirPlay TVs get both through mirroring.

## Decision

Reuse the whole capture and encode pipeline and replace only the last hop. The extension sends the same `video` /
`audio` notifications; for a `cast:` device the host cuts them into a live HLS stream, serves it on the LAN to that one
receiver, and tells the Default Media Receiver to play it (as a `LIVE` stream).

```
page video → captureStream → WebCodecs (H.264, AAC)
          → video/audio notifications → drift-host
          → Segmenter (2 s CMAF fragments)  → LiveStream (init + last 6 segments, in memory)
          → Relay (HTTP, receiver only)     ← Cast receiver fetches live.m3u8, init-N.mp4, seg-N.m4s
```

Modules (host): `mirror/fmp4.py` (fragmented MP4 boxes), `relay.py` (the HTTP server and playlist),
`cast_mirroring.py` (session: segmenter, start/stop, failure handling), routed from `app.py` by the `cast:` prefix.

## Rules it follows

- **Rule 3 (LAN only).** The relay binds to the one address of this computer that faces the receiver (found by
  connecting a UDP socket, no packet sent), on a random port. It closes any connection that doesn't come from the
  receiver's IP without answering. Paths contain a 128-bit random token; only `live.m3u8`, `init-N.mp4` and
  `seg-N.m4s` exist, nothing from disk, no listing. It stops with the session. It serves GET and HEAD only, with
  request size, time and connection limits.
- **The host trusts nothing.** The segmenter takes validated notifications; undecodable media is dropped and counted.
  Memory is bounded: 6 segments, 400 pending audio frames.
- **No new cloud, no telemetry.** Nothing leaves the LAN.

## Protocol change (additive, no version bump)

`mirror_start.audio.format` may be `aac` as well as `pcm_s16`. With `aac`, each `audio` notification carries one raw
AAC-LC frame (1024 samples, 44.1 kHz stereo; the host knows the AudioSpecificConfig). AirPlay devices refuse `aac`
with `invalid_message`; Cast devices take `aac` or no audio (PCM is ignored). A Cast receiver is now reported with
`mirror: true`. An older extension never sends `aac`, so it still works against the new host and sees Cast TVs as it
did before only if the host is old; a new extension against an old host sees `mirror: false` and behaves as before.

Fixtures: `valid/mirror_start-aac.json`, `invalid/invalid_message--audio-format-mp3.json`.

## Extension

- Cast sessions encode H.264 only, at most 1080p30 (`CAST_LADDER`; Chromecasts differ in what they decode, and HEVC is
  not safe). Step-downs stay on that ladder.
- Audio: `AudioEncoder` (`mp4a.40.2`, 128 kbit/s). Where the browser can't encode AAC (checked before the session
  starts, also in the offscreen document for the tab-capture path) the session has no sound.
- The mirror fallback when a Cast TV refuses a video now works, because Cast receivers are no longer in the
  "cannot mirror" set.

## Limits (say them in the docs)

- Delay of about 4–8 s behind the page (two 2 s segments before the TV starts, plus its buffer). No seeking in a
  mirrored stream; the TV's own pause works but then lags further.
- Sound lip-sync is by timestamps and not measured on real devices yet.
- No buffer bar: Cast reports none.
- Not verified on a real Chromecast or Android TV. The stream's well-formedness is tested by decoding it with ffmpeg
  (PyAV) in the tests; how a TV copes is for the testers.

## Alternatives considered

- Cast's own mirroring protocol (CastV2 + WebRTC/OpenScreen): no maintained Python sender; large and fragile.
- DASH or progressive MP4 (no HLS): the Default Media Receiver is picky about live progressive MP4; HLS fMP4 is its
  best-supported live format.
- Encoding audio in the host (ffmpeg): a heavy dependency in every installer; the browser already has an encoder.
