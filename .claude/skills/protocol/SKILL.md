---
name: protocol
description: How to add or change a drift native-messaging message end to end — TypeScript and Python validators, docs/protocol.md, shared fixtures in protocol/fixtures (valid/ and invalid/<code>--<name>.json), versioning rules, size limits, and the tests on both sides. Use when adding a request, response, event or field, changing limits or error codes, or when the extension and host disagree about a message.
---

# Protocol

Contract: `docs/protocol.md`. Implementations: `extension/src/protocol.ts` (`MESSAGES` table + `parse`) and
`host/src/drift_host/protocol.py` (same table + `parse`). They must accept and reject exactly the same messages. The shared fixtures hold them to it; where the two
languages differ by default, both sides were made explicit: string length is counted in UTF-16 code units (the host
encodes to count, TypeScript's `.length`), numbers must be finite (the host rejects the `inf` that `1e999` decodes to), and
URLs must start with the literal `http://` or `https://` and have a host.

## Changing a message — in one change

1. `docs/protocol.md`: the table row, limits, error codes.
2. Both `MESSAGES` tables (and the `Request`/`Response` TS types, the Python handler in `app.py`).
3. Fixtures: `protocol/fixtures/valid/<name>.json` for each new shape, and `invalid/<code>--<what>.json` for each new
   rule (the file name before `--` is the expected error code). Both test suites pick them up automatically.
4. Run `scripts/test.sh` — both sides read the same fixtures.

## Rules

- **Versioning.** A new message type is compatible within `"v": 1` when old peers fail cleanly: they answer
  `unknown_type`. A new field, even an optional one, is an unknown key in a closed shape, so an old peer refuses the
  whole message with `invalid_message`; add one only if the sender can cope with that refusal. Changing meaning, renaming, or making a field required is
  a version bump — needs approval and a design-doc update.
- **Closed shapes.** Unknown fields are rejected, never ignored. Every string has a max length (UTF-16 units), every list a max size, and
  every number must be finite and has a minimum; most have a maximum too, but positions (`position`, `duration`,
  `buffered`) are only bounded below. The page remote's seek is capped separately (`MAX_POSITION` in
  `background/overlay.ts`), outside the validators.
- **Envelope.** Requests and their responses carry `id`; events (host → extension) and notifications (extension →
  host, no response) never do; `error` may lack `id` when the request couldn't be read or answers a notification.
- **Spec kinds** (both validators): `str`, `num`, `oneOf`, `url`, `devices`, `pattern` (anchored, ≤ 256 chars),
  `bool`, `base64` (decoded-size cap, padded, non-empty), `obj` (nested closed shape). Add a kind to both or neither.
- **Errors** are snake_case constants from the shared list; no free-text from input.
- **Sizes.** Host → extension 1 MiB (Chrome's limit). Extension → host 3 MiB: mirroring media goes over native
  messaging (Phase 0 spike step 5 measured 2× the 4K60 bitrate), in chunks of at most 2 MiB video / 256 KiB audio.
  Anything bigger is split or doesn't belong on this channel. Oversized fixtures are built in test code, not
  committed.
