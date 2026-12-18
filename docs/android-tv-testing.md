# Testing Android TV / Chromecast support (preview)

Thank you for testing. drift can now send plain MP4 and HLS videos to Android TV, Google TV and Chromecast, and mirror the page to them. It doesn't pair. The TV and the computer must be on the same network (Wi-Fi without
"client isolation"), and the TV's "Chromecast built-in" must be on (it is by default).

## Set up

1. From the release page you were sent, download **drift-host** for your system (see [install.md](install.md)) and
   `drift-extension-<version>-unpacked.zip`. Unzip the extension, open `chrome://extensions`, turn on Developer mode,
   **Load unpacked**, and pick the folder. (Use the `-unpacked` zip: the other extension zip can't be loaded unpacked.)
2. Open a page with a plain MP4 or HLS video. Two easy ones: any direct `.mp4` link opened in a tab, or a page with a
   `<video src="….mp4">`.

## Check

1. Click the drift icon. **Your screens** should list the TV, with its model and "paired". Note its name.
2. Pick the TV and the video, then **Send to TV**. It should start on the TV within a few seconds.
3. Pause, resume, skip ±10 s and seek on the popup or the page remote: each works and the TV follows.
4. On the **TV's own remote**: pause, play, skip back and forward. The popup should follow. (This is the thing we
   most want to know; "it didn't follow" is a useful answer.)
5. Let the video play to the end, then press play: does it start again?
6. **Bring back**: does the page continue where the TV was?
7. A video that needs mirroring (YouTube, a blob player): it should mirror. Expect a delay of a few seconds before the picture appears and then about 4–8 s behind the page. Check picture, **sound** (in sync?), and what happens when you press pause on the TV's remote. Does a 1080p video look fine, and does it stay smooth for a few minutes? Try a video with a direct address that your TV refuses: does it fall back to mirroring?
8. Try an AirPlay TV or the same TV twice in a row if you have one: does the second send work right away?

## Report

Send: the TV model and Android/Google TV version, the browser and OS, what you did, what you saw, and the host log:

- macOS: `~/Library/Logs/drift/host.log`
- Windows: `%LOCALAPPDATA%\drift\Logs\host.log`
- Linux: `~/.local/state/drift/log/host.log`

The log has no video contents, only
addresses and errors; read it before you share it.
