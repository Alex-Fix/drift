# Android TV (Google Cast) support: design

Status: approved 2026-12-18 (issue #21). Scope of the first version: "Play on TV" only.

## Goal

Send the video from the browser to Android TV, Google TV and Chromecast devices, the way drift does for AirPlay TVs.
Nobody on the team owns an Android TV; friends test dev builds (see `docs/android-tv-testing.md`).

## Findings from the spike

- Android TV and Google TV include "Chromecast built-in", a Google Cast receiver. The Default Media Receiver plays an
  http(s) MP4 or HLS address given a URL and a content type. The Python library pychromecast (MIT) does discovery
  (mDNS), connection, load, pause, play, seek and media status.
- Mirroring over Cast has no public sender library, so it is out of scope. Later idea: capture the tab, encode it in
  drift-host and serve it as HLS for the receiver to fetch (needs its own design).
- No documented way to run a Cast receiver in the Android TV / Google TV emulator (not verified either way), so the
  logic is tested against a fake and real devices are tested by hand.

## Design

1. **No protocol change.** A Cast receiver appears in `devices` as `{ id: "cast:<uuid>", name, model, mirror: false,
   paired: true }`. The extension already treats a receiver that "can't mirror" as stream-only and a paired one as
   ready. `stream_start`, `stream_control`, `stream_stop` and `stream_status` are unchanged; the host routes by id.
2. **Host.** `cast.py` (the only module importing pychromecast): `CastReceivers` (scan, connect) and `CastPlayback`
   (the `playback.Playback` surface). `receivers.py`: `AllReceivers` merges both kinds; each scan runs alone, so a
   failure on one kind doesn't hide the other's receivers. `streaming.py` now asks the receivers for a `Playback`
   (`open_stream`) instead of building an AirPlay session itself.
3. **No pairing**, no credentials stored.
4. **Extension.** Cast receivers get no mirroring fallback: if a Cast receiver refuses a video, the popup says so
   instead of trying `mirror_start`. A video that would need mirroring shows the existing "can't mirror" state.
5. **Remote on the TV** (#23): Cast reports state changes by itself, so pause/play/seek from the TV's remote show in
   the popup through the normal `stream_status`. To be verified on a real device.

## Risks

- The receiver must be able to fetch the URL (same as AirPlay); some sources send CORS or cookie requirements that
  a Cast receiver enforces more strictly.
- Cast has format limits; MP4 (H.264/AAC) and HLS are the safe ones.
- pychromecast threads: calls cross to the event loop with `asyncio.to_thread` and `call_soon_threadsafe`.

## Tests

Unit tests with a fake Chromecast (state mapping, load/pause/seek, info, threads, connection loss, stop) and an app
level test (`stream_start` on a Cast id). Real receivers: a dev build and the checklist for testers.
