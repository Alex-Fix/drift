#!/usr/bin/env bash
# Render the Chrome Web Store images from the real built extension (popup.js, overlay.js, icons) with a stubbed
# chrome.* and invented sample data (docs/store/scenes/): five 1280×800 screenshots and the 440×280 promo tile.
# Output: docs/store/*.png. Run after changing anything the screenshots show.
# Usage: scripts/render-store-assets.sh
source "$(dirname "$0")/_common.sh"
require npm
require python3

chrome=""
for candidate in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" google-chrome google-chrome-stable chromium; do
  if [[ -x "$candidate" ]] || command -v "$candidate" >/dev/null 2>&1; then chrome="$candidate"; break; fi
done
[[ -n "$chrome" ]] || die "Chrome or Chromium not found"

store="$ROOT/docs/store"
stage="$(mktemp -d)"
server=""
cleanup() {
  if [[ -n "$server" ]]; then kill "$server" 2>/dev/null; wait "$server" 2>/dev/null || true; fi
  rm -rf "$stage"
}
trap cleanup EXIT

info "building the extension"
(cd "$EXT_DIR" && npm run --silent build >/dev/null)
cp "$EXT_DIR"/dist/{popup.js,popup.css,overlay.js} "$stage/"
cp -R "$EXT_DIR/dist/icons" "$stage/icons"
sed 's#<script type="module" src="popup.js"></script>#<script src="stub.js"></script><script type="module" src="popup.js"></script>#' \
  "$EXT_DIR/dist/popup.html" >"$stage/popup.html"
cp "$store"/scenes/* "$stage/"

port="$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')"
(cd "$stage" && exec python3 -m http.server "$port" --bind 127.0.0.1 >/dev/null 2>&1) &
server=$!
sleep 1

shot() { # <output name> <width> <height> <page and query>
  "$chrome" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=1 \
    --user-data-dir="$stage/profile-$1" --window-size="$2,$3" --virtual-time-budget=4000 \
    --screenshot="$store/$1.png" "http://127.0.0.1:$port/$4" >/dev/null 2>&1
  [[ -s "$store/$1.png" ]] || die "rendering $1 failed"
  info "$1.png"
}
q() { python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$1"; }

shot screenshot-1-send 1280 800 "scene.html?theme=midnight&view=send&h=$(q "Send the video you're watching to your AirPlay TV")&s=$(q "Pick your TV and press one button. drift finds the best way to get it there.")"
shot screenshot-2-stream 1280 800 "scene.html?theme=daylight&view=stream&remote=stream&h=$(q "Your TV plays it itself, in full quality")&s=$(q "For MP4 and HLS videos the TV fetches the stream on its own: no re-encoding, nothing keeping your computer busy.")"
shot screenshot-3-remote 1280 800 "scene.html?theme=midnight&popup=0&remote=stream&h=$(q "A remote, right on the page")&s=$(q "Pause, seek and skip from the page you're on, or bring the video back to it with one click.")"
shot screenshot-4-mirror 1280 800 "scene.html?theme=neon&view=mirror&art=concert&h=$(q "Everything else is mirrored, in sync")&s=$(q "Encoded by your graphics hardware up to 4K at 60 fps, with sound on the TV, and Stats for nerds when you're curious.")"
shot screenshot-5-themes 1280 800 "themes.html"
shot promo-440x280 440 280 "promo.html"
