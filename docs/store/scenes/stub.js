// A stand-in for chrome.* so the real popup (dist/popup.js) renders with sample data for the store screenshots.
// ?theme=midnight|daylight|neon  &view=send|stream|mirror. All names and titles are invented.
const q = new URLSearchParams(location.search);
const view = q.get("view") ?? "send";
const devices = [
  { id: "TV", name: "Living Room TV", model: "Samsung", mirror: true, paired: true },
  { id: "BED", name: "Bedroom TV", model: "LG", mirror: true, paired: true },
];
const candidates = [
  { url: "https://cdn.example/timelapse/master.m3u8", mime: undefined, title: "Mountain timelapse — 4K", duration: 754, position: 12, playing: true, drm: false, poster: "art-mountains.svg" },
  { url: undefined, mime: undefined, title: "Late-night concert, live", duration: undefined, position: 0, playing: false, drm: false, poster: "art-concert.svg" },
];
const stream = { kind: "stream", title: "Mountain timelapse — 4K", session: "s", device: "TV", mediaType: "streaming", state: "playing", position: 341, duration: 754, buffered: 42 };
const mirror = {
  kind: "mirror", title: "Late-night concert, live", session: "s", device: "TV", mode: "page", codec: "hevc", width: 3840, height: 2160, fps: 60, hostDropped: 0,
  bitrate: Array.from({ length: 60 }, (_, i) => 18 + 6 * Math.sin(i / 4) + (i % 7)),
  stats: { frames: 9000, droppedByEncoder: 0, sendAvgMs: 0.4, sendMaxMs: 6, longTasks: 0, audio: "on", quality: "HEVC 3840×2160 @ 60 fps", stepDowns: 0 },
};
const info = view === "stream" ? stream : view === "mirror" ? mirror : undefined;
window.chrome = {
  runtime: {
    sendMessage: async (m) => {
      if (m.kind === "host" && m.request.type === "hello") return { ok: true, response: { v: 1, id: "1", type: "hello", host: "1.0.0" } };
      if (m.kind === "host" && m.request.type === "scan") return { ok: true, response: { v: 1, id: "1", type: "devices", devices } };
      if (m.kind === "info") return { ok: true, info };
      return { ok: true };
    },
    onMessage: { addListener() {} },
    getManifest: () => ({ version: "1.0.0" }),
  },
  tabs: { query: async () => [{ id: 1 }], create: async () => ({}) },
  scripting: { executeScript: async () => [{ frameId: 0, result: view === "mirror" ? [candidates[1], candidates[0]] : candidates }] },
  storage: {
    local: {
      get: async (k) => ({ [k]: k === "theme" ? (q.get("theme") ?? "auto") : k === "statsOpen" ? view !== "send" : k === "receiver" ? "TV" : undefined }),
      set: async () => {},
    },
  },
};
