# Chrome Web Store listing

What goes into the Chrome Web Store developer dashboard for drift, kept here so it's reviewed like code. Images:
`docs/store/*.png`, rendered by `scripts/render-store-assets.sh` from the real extension (release design step 6).

## Store listing

**Name** (≤ 75 characters): `drift`

The store name stays plain: "AirPlay" is Apple's trademark, so it appears only to say what drift works with, and the
description says drift isn't affiliated with Apple.

**Summary** (≤ 132 characters):

> Send the video you're watching to your AirPlay TV: the TV plays it itself when it can, and the rest is mirrored.

**Category:** Tools · **Language:** English

**Description:**

> drift sends the video playing in your browser to a TV on your home network that supports AirPlay 2, with one button.
>
> • Play on TV: when a video has a plain address (MP4 or HLS), your TV fetches and plays it itself, in full quality.
> Your computer only sends commands, so it stays free while you watch.
> • Mirroring for everything else: drift encodes the page's video on your computer's graphics hardware where there is an
> encoder for it (H.264 falls back to software encoding when there is none), up to 4K at 60 frames per second, with the
> sound on the TV. If your TV can't play a video's address, drift switches to
> mirroring by itself.
> • A remote right on the page: pause, seek and skip from the page you're on, or bring the video back to it where the
> TV was.
> • Stats for nerds: position and buffer while the TV streams; quality, bitrate, dropped frames and the cost to the
> page while mirroring.
> • Three themes: Midnight Glass and Daylight follow your system; Neon Cinema is there when you want it.
>
> drift needs its free companion app, drift-host, for macOS, Windows or Linux: the extension shows a download button
> the first time. The first time you use a TV, it shows a PIN to pair with drift.
>
> Private by design: drift has no accounts, no servers and no analytics. It talks only to devices on your local
> network, and only when you press Send to TV. Videos protected by DRM (Netflix, Disney+ and similar) are never
> captured or sent.
>
> Works with AirPlay 2 TVs that pair with a PIN (tested on Samsung). Apple TV and other receivers that require
> Apple's FairPlay aren't supported.
>
> drift is open source (MIT): https://github.com/Alex-Fix/drift
> AirPlay is a trademark of Apple Inc. drift is not affiliated with or endorsed by Apple.

**Images:**

| File | Use |
|---|---|
| `icon-128.png` (extension/src/icons) | Store icon |
| `screenshot-1-send.png` | Screenshot 1: sending a video |
| `screenshot-2-stream.png` | Screenshot 2: the TV streams it, with Stats for nerds |
| `screenshot-3-remote.png` | Screenshot 3: the remote on the page |
| `screenshot-4-mirror.png` | Screenshot 4: mirroring, with the bitrate graph |
| `screenshot-5-themes.png` | Screenshot 5: the three themes |
| `promo-440x280.png` | Small promo tile |

**Homepage:** https://github.com/Alex-Fix/drift · **Support:** https://github.com/Alex-Fix/drift/issues

## Privacy practices

**Single purpose:**

> Send a video playing in the current tab to an AirPlay TV on the user's local network, and control it there.

**Permission justifications:**

| Permission | Justification |
|---|---|
| `activeTab` | Finds the videos on the tab the user opened drift on, only after they click the drift icon. No access to other tabs or sites. |
| `scripting` | Runs drift's own scripts in that tab: listing its videos, pausing or resuming the page's video, the remote shown over the video, and (when mirroring) capturing the video the user chose. |
| `nativeMessaging` | Talks to drift-host, the companion app that speaks AirPlay to the TV on the local network. |
| `tabCapture` | Mirroring fallback when a page doesn't allow capturing its video directly: captures only the tab the user is sending, only after they click Send to TV, cropped to the video. Never used for DRM-protected video. |
| `offscreen` | Runs that tab capture and its video encoder in an offscreen document while the popup is closed. |
| `storage` | Remembers the last chosen TV, the theme, and whether Stats for nerds is open, on this device only. |

**Remote code:** No, drift doesn't use remote code. All code ships in the extension package.

**Data usage:** drift collects none of the listed data types, and the three certifications apply: data isn't sold to
third parties, isn't used or transferred for purposes unrelated to the single purpose, and isn't used to determine
creditworthiness or for lending.

**Privacy policy:** https://github.com/Alex-Fix/drift/blob/main/docs/privacy.md

## Distribution

Public, all regions. Extension id: `oggklijkemjdmchnglnfodcbicpjcmdn` (first draft upload, 2026-12-04), in
`host/src/drift_host/install.py` (`STORE_EXTENSION_ID`), the installers, and, through the store's public key in
`extension/build.mjs`, every development build. Upload `npm run build:store` output only: it has no `key`.
