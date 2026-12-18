# Privacy

drift has no accounts, no servers and no analytics. Nothing about you or what you watch is collected, sent to the
developers, or shared with anyone. This page says exactly what drift does with data, because the extension can see the
page you use it on.

## What stays on your devices

- **Your choices** — the last TV you picked, the theme, and whether Stats for nerds is open — are kept in the browser's
  extension storage on this device.
- **Pairing with a TV** creates a key that lets drift connect to that TV again. drift-host keeps it in a file only your
  user account can read: `~/Library/Application Support/drift/receivers.json` on macOS,
  `~/.local/share/drift/receivers.json` on Linux, `%LOCALAPPDATA%\drift\receivers.json` on Windows. Delete the file to
  forget your TVs.
- **drift-host's log** records technical events (sessions starting and stopping, errors, frame statistics) to help fix
  problems: `~/Library/Logs/drift/host.log` on macOS, `~/.local/state/drift/log/host.log` on Linux,
  `%LOCALAPPDATA%\drift\Logs\host.log` on Windows. It never contains the address or title of what you watch. It stays on
  your computer unless you choose to share it.

## What goes over your local network

drift talks only to devices on your local network, and only to send what you asked for:

- **Finding TVs:** drift-host listens for AirPlay devices and for Chromecast / Android TV devices on your network (mDNS/Bonjour), as any AirPlay or Cast app does.
- **When you press Send to TV:** if the video has a plain address (MP4 or HLS), that address goes to your TV, which then
  loads the video from the same website your browser got it from. Otherwise drift sends the video and sound themselves
  (mirroring), encrypted, from your computer to your TV. To a Chromecast or Android TV, mirroring works differently:
  drift-host starts a small web server on your computer, reachable only from that TV's address on your local network
  (random address, nothing else is served), and the TV loads the live picture from it. It stops when mirroring stops.
  This stream is not encrypted: anyone who could read your local network's traffic could see it.
- Nothing else is sent, and nothing at all happens until you press Send to TV.

## What drift reads on the page

When you open drift's popup on a tab, drift lists that tab's videos (their address, title, length and poster image) to
show them to you. This happens only on the tab where you clicked the drift icon, and nothing of it leaves your devices
except what goes to your TV as described above. The popup shows a video's poster image by loading it from the website
that page already uses, without telling that website where the request came from.

Videos protected by DRM (Netflix, Disney+ and similar) are never captured or sent.

## Links

The only time drift opens anything on the internet is when you click **Download** in its popup: that opens drift's
download page on GitHub (https://github.com/Alex-Fix/drift/releases) in a new tab.

## Changes and contact

This policy changes only with drift's source code, so its history is public:
https://github.com/Alex-Fix/drift/commits/main/docs/privacy.md. Questions: https://github.com/Alex-Fix/drift/issues.
