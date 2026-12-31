// The source catalog: English. Its keys are the keys every other language must have (they're typed against it, so a
// missing key is a compile error). `{name}` marks a value filled in by t(key, { name }). Not translated anywhere:
// product names (drift, AirPlay, Chromecast, Android TV, Google TV, FairPlay), error codes, shell commands, units.
export const en = {
  // ---- popup.html: static text, aria-labels, placeholders ----
  "ui.theme": "Theme",
  "ui.rescan": "Search for TVs again",
  "ui.seek": "Position in the video",
  "ui.backBy": "Back {seconds} s",
  "ui.forwardBy": "Forward {seconds} s",
  "ui.pause": "Pause",
  "ui.play": "Play",
  "ui.bringBack": "Bring back to this computer",
  "ui.stop": "Stop",
  "ui.stopMirroring": "Stop mirroring",
  "ui.statsTitle": "Stats for nerds",
  "ui.bitrateChart": "Bitrate over the last minute",
  "ui.downloadHost": "Download drift-host",
  "ui.yourScreens": "Your screens",
  "ui.receiver": "Receiver",
  "ui.pair": "Pair…",
  "ui.pairSubmit": "Pair",
  "ui.cancel": "Cancel",
  "ui.pinPlaceholder": "PIN",
  "ui.pinLabel": "PIN shown on the TV",
  "ui.onThisPage": "On this page",
  "ui.video": "Video",
  "ui.sendToTv": "Send to TV",
  "ui.sendInstead": "Send this instead",

  // ---- popup.ts: statuses and notes ----
  "status.searching": "Searching…",
  "status.noTvs": "No TVs found. Check that the TV is on, and that AirPlay (or Chromecast built-in) is enabled.",
  "status.noTvsMac":
    "On a Mac, also check System Settings › Privacy & Security › Local Network, and allow your browser and drift-host if they are listed.",
  "status.installHost": "Install drift-host to find your TVs.",
  "status.hostUnavailable": "drift-host unavailable",
  "status.needsPairing": "drift needs to pair with {name} once.",
  "status.askingPin": "Asking {name} for a PIN…",
  "status.typePin": "Type the PIN shown on {name}.",
  "status.pairing": "Pairing…",
  "status.paired": "Paired with {name}.",
  "status.noVideo": "No video on this page.",
  "status.drm": "DRM-protected",
  "status.pickTv": "Pick a TV that can play it",
  "status.connecting": "Connecting to {name}…",
  "status.waiting": "Waiting for {name}… a TV can take up to 20 seconds after the last session.",
  "status.theTv": "the TV",

  // ---- receivers ----
  "receiver.cantMirror": "{name} — can't mirror",
  "receiver.notPaired": "{name} — not paired",
  "device.paired": "paired",
  "device.unpaired": "not paired",
  "device.cantMirror": "can't mirror",

  // ---- how a video will be sent ----
  "hint.stream": "The TV plays this video itself, in full quality.",
  "hint.mirror": "Mirrored from this tab (the TV can't fetch this video itself).",
  "badge.stream": "Full quality · TV streams it",
  "badge.mirror": "Mirrored from this tab",
  "badge.statsStream": "TV streams it",
  "badge.statsMirrorTab": "Mirroring · tab capture",
  "badge.statsMirror": "Mirroring",

  // ---- explanations of errors (the code is the key's suffix) ----
  "error.mirror_unsupported":
    "This receiver can't mirror from drift (AirPlay TVs that need Apple's FairPlay; Chromecast and Android TV only play video addresses).",
  "error.mirror_failed": "The receiver refused to mirror. Check that AirPlay is on and try again.",
  "error.device_unreachable":
    "Couldn't reach the receiver. If you just stopped mirroring, it needs up to 20 seconds; otherwise check it's on.",
  "error.unknown_device": "That receiver isn't on the network any more. Search again.",
  "error.pairing_required": "Pair with this receiver first.",
  "error.pairing_failed": "Pairing didn't work. Check the PIN on the TV and try again.",
  "error.session_unknown": "That session already ended.",
  "error.stream_failed": "The receiver couldn't play this video.",
  "error.internal_error": "drift-host hit an internal error; its log has the details.",
  "error.no_video": "That video isn't on the page any more.",
  "error.drm": "This video is DRM-protected; drift can't mirror it.",
  "error.capture_failed": "Chrome can't capture this video (it may come from another site). Try the site's own page.",
  "error.encoder_unavailable": "This computer can't encode video for mirroring.",
  "error.host_missing":
    "drift-host isn't installed for this browser. Run scripts/install-host.sh --extension-id <this extension's id>.",
  "error.host_silent": "drift-host didn't answer in time. Try again.",
  "error.unknown": "Something went wrong ({error}).",
  // why the background ended a session (follows "Stopped … (")
  "why.capture_ended": "the video stopped being captured — the page may have changed or reloaded",
  "why.replaced": "you sent something else",
  "why.brought_back": "you brought it back to the page",
  "why.tab_closed": "the tab was closed",

  // ---- now playing: streaming ----
  "stream.loading": "Loading on {receiver}…",
  "stream.playing": "Playing on {receiver}",
  "stream.paused": "Paused on {receiver}",
  "stream.ended": "Finished on {receiver}",
  "stream.stopped": "Stopped playing on {receiver}",
  "stream.stoppedWhy": "Stopped playing on {receiver} ({why})",
  "stream.failed": "{receiver} couldn't play it",
  "stream.fallingBack": "{receiver} couldn't play it directly",
  "stream.switching": "Switching to mirroring…",
  "stream.backOnPage": "Back on the page",
  "stream.live": "live",
  "stream.buffered": "{seconds} s buffered",
  "stream.byTv": "played by the TV itself",

  // ---- now playing: mirroring ----
  "mirror.title": "Mirroring to {receiver}",
  "mirror.titlePaused": "Mirroring to {receiver} · paused",
  "mirror.stopped": "Stopped mirroring to {receiver}",
  "mirror.stoppedWhy": "Stopped mirroring to {receiver} ({why})",
  "mirror.tabCapture": "tab capture",
  "mirror.fellBack": "streaming wasn't possible, mirroring instead",
  "mirror.soundOn": "with sound",
  "mirror.soundOff": "no sound on the page",
  "mirror.soundUnavailable": "sound unavailable",
  "mirror.steppedDown": "quality lowered {count}× to keep up",
  "mirror.framesSkipped": "frames skipped: {count}",
  "mirror.pageCost": "page cost {avg} ms/frame (max {max})",
  "mirror.longTasks": "long tasks: {count}",

  // ---- stats for nerds ----
  "stat.state": "State",
  "stat.format": "Format",
  "stat.position": "Position",
  "stat.length": "Length",
  "unit.s": "s",
  "unit.ms": "ms",
  "unit.mbps": "Mbit/s",
  "unit.fps": "fps",
  "stat.buffered": "Buffered",
  "stat.quality": "Quality",
  "stat.bitrate": "Bitrate",
  "stat.dropped": "Dropped",
  "stat.skipped": "Skipped",
  "stat.pageCost": "Page cost",
  "stat.sound": "Sound",
  "stat.file": "File",
  "stat.soundOn": "on the TV",
  "stat.soundNone": "none",
  "stat.soundUnavailable": "unavailable",
  "state.loading": "loading",
  "state.playing": "playing",
  "state.paused": "paused",
  "state.ended": "ended",
  "state.stopped": "stopped",
  "state.failed": "failed",

  // ---- themes ----
  "theme.auto": "Match the system",

  // ---- the companion app ----
  "host.missingTitle": "drift needs its companion app",
  "host.missingText":
    "drift-host talks to your TV over your local network. Install it once, then open this popup again.",
  "host.outdatedTitle": "Update drift-host",
  "host.outdatedText": "This version of drift needs drift-host {needed} or newer (you have {have}).",
  "host.downloadFor": "Download for {platform}",

  // ---- the remote on the page ----
  "remote.bringBackLabel": "Bring back to this page",
  "remote.bringBack": "Bring back",
} as const;
