// The popup's decisions, kept free of the DOM and Chrome APIs so they're unit-tested.
import { chooseMode } from "../background/cast";

export { seekTarget, toggleAction } from "../background/cast";
import type { Candidate } from "../content/candidates";
import type { CastInfo, CaptureStats, MirrorInfo, StreamInfo } from "../messages";
import type { DeviceInfo } from "../protocol";
import { t, type Key } from "../i18n";

/** Why the user can't mirror to this receiver right now, or undefined if they can. */
export function blocked(device: DeviceInfo | undefined): "none" | "unsupported" | "unpaired" | undefined {
  if (device === undefined) return "none";
  if (device.mirror === false) return "unsupported";
  if (device.paired === false) return "unpaired";
  return undefined;
}

/** Why this video can't be sent to this receiver, or undefined. A receiver that can't mirror can still stream. */
export function cantSend(
  device: DeviceInfo | undefined,
  video: Pick<Candidate, "url" | "mime" | "drm">,
): "drm" | "none" | "unsupported" | "unpaired" | undefined {
  if (video.drm) return "drm";
  if (device === undefined) return "none";
  if (device.mirror === false && chooseMode(video).mode === "mirror") return "unsupported";
  if (device.paired === false) return "unpaired";
  return undefined;
}

/** How "Send to TV" will send this video. */
export function sendHint(video: Pick<Candidate, "url" | "mime">): string {
  return t(chooseMode(video).mode === "stream" ? "hint.stream" : "hint.mirror");
}

export function receiverLabel(device: DeviceInfo): string {
  const name = device.model ? `${device.name} (${device.model})` : device.name;
  switch (blocked(device)) {
    case "unsupported":
      return t("receiver.cantMirror", { name });
    case "unpaired":
      return t("receiver.notPaired", { name });
    default:
      return name;
  }
}

/** The receiver to preselect: the remembered one if it can still mirror, else the first that can. */
export function pickReceiver(devices: readonly DeviceInfo[], remembered: string | undefined): string | undefined {
  const usable = devices.filter((d) => d.mirror !== false);
  return (usable.find((d) => d.id === remembered) ?? usable[0])?.id;
}

/** Error code (or the extension's own error text) → the catalog entry that explains it. */
const EXPLANATIONS: Record<string, Key> = {
  // host
  mirror_unsupported: "error.mirror_unsupported",
  mirror_failed: "error.mirror_failed",
  device_unreachable: "error.device_unreachable",
  unknown_device: "error.unknown_device",
  pairing_required: "error.pairing_required",
  pairing_failed: "error.pairing_failed",
  session_unknown: "error.session_unknown",
  stream_failed: "error.stream_failed",
  internal_error: "error.internal_error",
  // extension
  no_video: "error.no_video",
  drm: "error.drm",
  capture_failed: "error.capture_failed",
  encoder_unavailable: "error.encoder_unavailable",
  "drift-host is not running or not installed": "error.host_missing",
  "drift-host did not answer": "error.host_silent",
  // why the background ended a session
  capture_ended: "why.capture_ended",
  replaced: "why.replaced",
  brought_back: "why.brought_back",
  tab_closed: "why.tab_closed",
};

export function explain(error: string): string {
  const key = EXPLANATIONS[error] ?? EXPLANATIONS[error.replaceAll(" ", "_")];
  return key === undefined ? t("error.unknown", { error }) : t(key);
}

export function castSummary(info: CastInfo, receiver: string): { title: string; detail: string } {
  return info.kind === "stream" ? streamSummary(info, receiver) : mirrorSummary(info, receiver);
}

/** The catalog entries for what the TV reports; the remote on the page uses them too. */
export const STREAM_TITLES: Record<StreamInfo["state"], Key> = {
  loading: "stream.loading",
  playing: "stream.playing",
  paused: "stream.paused",
  ended: "stream.ended",
  stopped: "stream.stopped",
  failed: "stream.failed",
};

export function streamSummary(info: StreamInfo, receiver: string): { title: string; detail: string } {
  if (info.fallingBack === true) {
    return { title: t("stream.fallingBack", { receiver }), detail: t("stream.switching") };
  }
  if (info.stopped === "brought_back") return { title: t("stream.backOnPage"), detail: "" };
  if (info.stopped !== undefined) {
    const title =
      info.stopped === "stopped"
        ? t("stream.stopped", { receiver })
        : t("stream.stoppedWhy", { receiver, why: explain(info.stopped) });
    return { title, detail: "" };
  }
  const time =
    info.position === undefined
      ? []
      : [
          info.duration === undefined
            ? `${clock(info.position)} · ${t("stream.live")}`
            : `${clock(info.position)} / ${clock(info.duration)}`,
        ];
  const buffered = info.buffered === undefined ? [] : [t("stream.buffered", { seconds: Math.round(info.buffered) })];
  return {
    title: t(STREAM_TITLES[info.state], { receiver }),
    detail: [...time, ...buffered, t("stream.byTv")].join(" · "),
  };
}

/** 75 → "1:15", 3723 → "1:02:03". */
export function clock(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  const [h, m, s] = [Math.floor(whole / 3600), Math.floor((whole % 3600) / 60), whole % 60];
  const pad = (n: number) => String(n).padStart(2, "0");
  return h > 0 ? `${String(h)}:${pad(m)}:${pad(s)}` : `${String(m)}:${pad(s)}`;
}

export function mirrorSummary(info: MirrorInfo, receiver: string): { title: string; detail: string } {
  const started = `${info.codec === "hevc" ? "HEVC" : "H.264"} ${String(info.width)}×${String(info.height)} @ ${String(info.fps)} ${t("unit.fps")}`;
  const quality = info.stats?.quality ?? started; // stats follow resizes and step-downs
  if (info.stopped !== undefined) {
    const title =
      info.stopped === "stopped"
        ? t("mirror.stopped", { receiver })
        : t("mirror.stoppedWhy", { receiver, why: explain(info.stopped) });
    return { title, detail: quality };
  }
  const mode = info.mode === "tab" ? [t("mirror.tabCapture")] : [];
  const fellBack = info.fellBack === true ? [t("mirror.fellBack")] : [];
  return {
    title: t("mirror.title", { receiver }),
    detail: [...fellBack, quality, ...mode, ...statsLine(info.stats)].join(" · "),
  };
}

function statsLine(stats: CaptureStats | undefined): string[] {
  if (stats === undefined) return [];
  const audio =
    stats.audio === "on"
      ? t("mirror.soundOn")
      : stats.audio === "off"
        ? t("mirror.soundOff")
        : t("mirror.soundUnavailable");
  const parts = [audio];
  if (stats.stepDowns > 0) parts.push(t("mirror.steppedDown", { count: stats.stepDowns }));
  if (stats.droppedByEncoder > 0) parts.push(t("mirror.framesSkipped", { count: stats.droppedByEncoder }));
  parts.push(t("mirror.pageCost", { avg: stats.sendAvgMs, max: stats.sendMaxMs }));
  if (stats.longTasks > 0) parts.push(t("mirror.longTasks", { count: stats.longTasks }));
  return parts;
}

// ---- the redesigned popup (Play on TV design, implementation step 6) ----------------------------------------------

export type ThemeChoice = "auto" | "midnight" | "daylight" | "neon";

/** "auto" follows the system: Midnight Glass when it's dark, Daylight when it's light. */
export const THEMES: readonly { id: ThemeChoice; name: () => string }[] = [
  { id: "auto", name: () => t("theme.auto") },
  { id: "midnight", name: () => "Midnight Glass" }, // the themes' own names, like product names, aren't translated
  { id: "daylight", name: () => "Daylight" },
  { id: "neon", name: () => "Neon Cinema" },
];

export function parseTheme(value: unknown): ThemeChoice {
  return THEMES.find((theme) => theme.id === value)?.id ?? "auto";
}

/** The line under a receiver's name. */
export function deviceDetail(device: DeviceInfo): string {
  const parts = [device.model ?? "AirPlay", t(device.paired === false ? "device.unpaired" : "device.paired")];
  if (device.mirror === false) parts.push(t("device.cantMirror"));
  return parts.join(" · ");
}

export function modeBadge(video: Pick<Candidate, "url" | "mime">): string {
  return t(chooseMode(video).mode === "stream" ? "badge.stream" : "badge.mirror");
}

/** The video to preselect: the first one playing, else the first one drift may send. */
export function pickVideo(videos: readonly Pick<Candidate, "drm" | "playing">[]): number | undefined {
  const index = videos.findIndex((v) => v.playing && !v.drm);
  if (index >= 0) return index;
  const sendable = videos.findIndex((v) => !v.drm);
  return sendable >= 0 ? sendable : videos.length > 0 ? 0 : undefined;
}

/** How much of the stream has played and how much more is loaded, as fractions of its length (none when live). */
export function progress(info: StreamInfo): { played: number; buffered: number } | undefined {
  if (info.duration === undefined || info.duration <= 0 || info.position === undefined) return undefined;
  const fraction = (seconds: number) => Math.min(1, Math.max(0, seconds / (info.duration ?? 1)));
  const played = fraction(info.position);
  return { played, buffered: fraction(info.position + (info.buffered ?? 0)) - played };
}

export function statsBadge(info: CastInfo): string {
  if (info.kind === "stream") return t("badge.statsStream");
  return t(info.mode === "tab" ? "badge.statsMirrorTab" : "badge.statsMirror");
}

/** Stats for nerds: label → value rows. */
export function statRows(info: CastInfo): [string, string][] {
  if (info.kind === "stream") {
    return [
      [t("stat.state"), t(`state.${info.state}`)],
      [t("stat.format"), info.mediaType === "streaming" ? "HLS" : t("stat.file")],
      [t("stat.position"), info.position === undefined ? "—" : clock(info.position)],
      [t("stat.length"), info.duration === undefined ? t("stream.live") : clock(info.duration)],
      [t("stat.buffered"), info.buffered === undefined ? "—" : `+${String(Math.round(info.buffered))} ${t("unit.s")}`],
    ];
  }
  const codec = info.codec === "hevc" ? "HEVC" : "H.264";
  const quality =
    info.stats?.quality ??
    `${codec} ${String(info.width)}×${String(info.height)} @ ${String(info.fps)} ${t("unit.fps")}`;
  const latest = [...(info.bitrate ?? [])].reverse().find((mbps) => mbps > 0);
  const stats = info.stats;
  return [
    [t("stat.quality"), quality],
    [t("stat.bitrate"), latest === undefined ? "—" : `${latest.toFixed(1)} ${t("unit.mbps")}`],
    [t("stat.dropped"), String(info.hostDropped ?? 0)],
    [t("stat.skipped"), String(stats?.droppedByEncoder ?? 0)],
    [t("stat.pageCost"), stats === undefined ? "—" : `${String(stats.sendAvgMs)} ${t("unit.ms")}`], // per frame, on the page's thread
    [
      t("stat.sound"),
      stats === undefined
        ? "—"
        : stats.audio === "on"
          ? t("stat.soundOn")
          : stats.audio === "off"
            ? t("stat.soundNone")
            : t("stat.soundUnavailable"),
    ],
  ];
}

/** SVG paths for a sparkline of `values` in a `width`×`height` box: the line, and the area under it. */
export function sparkline(values: readonly number[], width: number, height: number): { line: string; area: string } {
  const top = Math.max(...values, 0.001) * 1.1;
  const step = values.length > 1 ? width / (values.length - 1) : width;
  const point = (value: number, i: number) =>
    `${String(Math.round(i * step * 10) / 10)} ${String(Math.round((height - (value / top) * (height - 2)) * 10) / 10)}`;
  const line = values.map((value, i) => `${i === 0 ? "M" : "L"}${point(value, i)}`).join(" ");
  return { line, area: `${line} L${String(width)} ${String(height)} L0 ${String(height)} Z` };
}

// ---- the companion app (release design 2026-11-25, step 5) ---------------------------------------------------------

/** Where users get drift-host: a fixed address, never built from anything the host or a page sends. */
export const DOWNLOAD_URL = "https://github.com/Alex-Fix/drift/releases/latest";
export const HOST_MISSING = "drift-host is not running or not installed"; // NativeClient's error when the port fails

export type HostProblem = { kind: "missing" } | { kind: "outdated"; host: string; needed: number };

/** The leading number of a version ("1.0.0rc1" → 1), or undefined. */
export function major(version: string): number | undefined {
  const match = /^(\d+)\./.exec(version);
  return match?.[1] === undefined ? undefined : Number(match[1]);
}

/**
 * Whether drift-host needs installing or updating: the native port failed, or the host's major version is older
 * than the extension's (`hello` reports it). A newer host is fine; the extension updates itself from the store.
 */
export function hostProblem(
  error: string | undefined,
  hostVersion: string | undefined,
  extensionVersion: string,
): HostProblem | undefined {
  if (error === HOST_MISSING) return { kind: "missing" };
  const host = hostVersion === undefined ? undefined : major(hostVersion);
  const needed = major(extensionVersion);
  if (hostVersion !== undefined && host !== undefined && needed !== undefined && host < needed) {
    return { kind: "outdated", host: hostVersion, needed };
  }
  return undefined;
}

export type Platform = "macOS" | "Windows" | "Linux";

/** The OS to offer a download for, from `navigator.userAgentData.platform` or `navigator.platform`. */
export function platformOf(platform: string): Platform | undefined {
  const name = platform.toLowerCase();
  if (name.startsWith("mac")) return "macOS";
  if (name.startsWith("win")) return "Windows";
  if (name.includes("linux") || name.includes("x11")) return "Linux";
  return undefined;
}

export function hostCard(
  problem: HostProblem,
  platform: Platform | undefined,
): { title: string; text: string; button: string } {
  const button = platform === undefined ? t("ui.downloadHost") : t("host.downloadFor", { platform });
  if (problem.kind === "missing") {
    return { title: t("host.missingTitle"), text: t("host.missingText"), button };
  }
  return {
    title: t("host.outdatedTitle"),
    text: t("host.outdatedText", { needed: problem.needed, have: problem.host }),
    button,
  };
}

/** What the empty TV list says. macOS can block the helper's search (Local Network permission) without asking. */
export function noTvsNote(platform: Platform | undefined): string {
  return platform === "macOS" ? `${t("status.noTvs")} ${t("status.noTvsMac")}` : t("status.noTvs");
}
