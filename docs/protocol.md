# Native-messaging protocol

The extension's service worker talks to `drift-host` over
[Chrome native messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging): each
message is a 32-bit length in native byte order followed by that many bytes of UTF-8 JSON.

Code: `extension/src/protocol.ts`, `host/src/drift_host/protocol.py`. Fixtures: `protocol/fixtures/valid/` and `protocol/fixtures/invalid/<code>--<name>.json`. Changing a
message: `protocol` skill.

## Envelope

Every message is a JSON object with:

| Field | Type | Notes |
|---|---|---|
| `v` | `1` | Protocol version. A different integer → `error` `unsupported_version`; a missing or non-integer `v` (a string, a fraction, a boolean) → `invalid_message`. |
| `type` | string | One of the types below. Unknown → `error` `unknown_type`. |
| `id` | string, 1–64 chars | Set on requests; echoed on the response. Events and notifications have none. |

Unknown fields are rejected (`invalid_message`), never ignored. Numbers must be finite: a literal such as `1e999` is
`invalid_message` on both sides.

History within `"v": 1`: `play` / `control` / `stop` / `status` (pyatv's `POST /play`, which AirPlay 2 TVs refuse)
were replaced by the `stream_*` messages (design 2026-11-14). The extension and host ship together and nothing else
spoke them, so the version stayed 1.

## Limits

- Extension → host: at most 3 MiB per message — a 2 MiB video chunk, base64-encoded, plus JSON (Chrome allows
  64 MiB). The host checks the length header and refuses a larger message before reading it: it answers one `error`
  `message_too_large` without `id` and then exits, because the unread bytes leave the stream out of sync. The browser
  closes the pipe, which ends any running mirroring or stream session.
- Host → extension: at most 1 MiB (Chrome's limit).
- Strings (non-empty; length counted in UTF-16 code units, as JavaScript does, so a character outside the Basic
  Multilingual Plane counts 2 on both sides): ids 64, device ids 128, device `name` and `model` 256, the `hello`
  response's `host` 32, URLs 8 KiB. Session ids: 32 lowercase hex characters.
- URLs (`stream_start.url`): must start with the literal `http://` or `https://` (lower case) followed by a non-empty
  host; anything else is `unsupported_url`. `http:example.com`, `https:///example.com`, `file:` and `data:` are
  refused.
- Lists and numbers: at most 64 devices per `devices` response; `width` and `height` integers 16–8192; `ts` and
  `dropped` integers 0–2^53; `timeout_ms` integer 500–10000; positions, `duration` and `buffered` any finite number
  ≥ 0 (no upper bound).
- Media: video chunks at most 2 MiB decoded, decoder records 64 KiB, audio chunks 256 KiB. Base64 must be padded and
  non-empty.

## Requests (extension → host) and responses

| Request | Fields | Response |
|---|---|---|
| `hello` | — | `hello` with `host` (version string) |
| `scan` | `timeout_ms` (500–10000, optional, default 3000) | `devices` with `devices: [{ id, name, model?, mirror?, paired? }]` (`mirror`: the receiver can mirror; `paired`: drift has pairing credentials for it; both booleans, always sent by the host, absent from older hosts) |
| `pair_begin` | `device` | `ok` once the receiver shows its PIN |
| `pair_pin` | `device`, `pin` (4–8 digits) | `ok` when paired; `pairing_failed` for a wrong PIN, no pairing waiting, or a PIN that arrives more than 180 s after `pair_begin` (ask again with `pair_begin`) |
| `mirror_start` | `device`, `audio?` = `{ format: "pcm_s16", rate: 44100, channels: 2 }` (absent: video only) | `mirror_started` with `session`; replaces a running session |
| `mirror_stop` | `session` | `ok` |
| `stream_start` | `device`, `url` (`http`/`https`), `media_type` (`file`: MP4/MOV \| `streaming`: HLS), `position?` (seconds ≥ 0) | `stream_started` with `session`; the receiver fetches the URL itself. Replaces a running session (mirroring or stream) |
| `stream_control` | `session`, `action` (`pause` \| `resume` \| `seek`), `position?` (seconds; required for `seek`) | `ok` |
| `stream_stop` | `session` | `ok` |

Any request can instead get `error` with `code` (snake_case constant). The `error` carries the request's `id` when it
is a string of 1–64 characters; a request whose `id` is missing, not a string or not a valid id gets an `error`
without `id`, which the extension cannot match to a request. The host sends at most one `error` per code per second
when the `id` is missing or not a string (a further one in that second is dropped); other refused requests are always
answered.

## Events (host → extension, no `id`)

| Event | Fields |
|---|---|
| `mirror_status` | `session`, `state` (`mirroring` \| `stopped`), `reason?` (an error code; `mirror_failed` when the receiver ended it), `codec?`, `width?`, `height?`, `dropped?` (frames dropped so far) |
| `stream_status` | `session`, `state` (`loading` \| `playing` \| `paused` \| `ended` \| `stopped` \| `failed`), `reason?` (an error code, with `stopped` / `failed`; `stream_failed` when the receiver couldn't play the URL), `position?`, `duration?` (absent for live streams), `buffered?` (seconds loaded ahead of the position) |

## Notifications (extension → host, no `id`, no response)

Media for a running mirroring session, at frame rate. The host handles them in arrival order; `ts` is microseconds on
the capture clock (the host anchors the first one of a session to its NTP clock, so audio and video share an origin).

| Notification | Fields |
|---|---|
| `video` | `session`, `ts`, `key` (keyframe), `data` (base64: NAL units, each with a 4-byte big-endian length), `config?` = `{ codec: "h264" \| "hevc", record (base64 avcC / hvcC), width, height }` — required with the first keyframe and whenever the decoder setup changes |
| `audio` | `session`, `ts`, `data` (base64: interleaved s16le stereo, 44.1 kHz) |

Media for a session that isn't running gets one `error` `session_unknown` without `id` (at most one per code per
second). When the host falls behind it drops media and, after a dropped video frame, skips deltas until the next
keyframe; `mirror_status.dropped` counts them.

## Error codes

`invalid_message`, `unsupported_version`, `unknown_type`, `message_too_large`, `unknown_device`,
`unsupported_url`, `pairing_required`, `device_unreachable`, `internal_error`, `mirror_unsupported` (the receiver
can't mirror: no Screen feature, or it needs FairPlay), `mirror_failed` (the receiver refused or ended the session),
`session_unknown`, `pairing_failed`, `stream_failed` (the receiver refused the URL, couldn't play it, or ended the
stream session).

An `error` has only `v`, `type`, `code` and optionally `id`: no message text, and nothing from the request (URLs,
headers, page content) is echoed. The strict parsers reject any other field.
