// The theme values the page remote (content/overlay.ts) paints with. The popup's own source of truth is
// popup/popup.css, which is plain CSS and can't import this: test/theme.test.ts fails when the two drift apart, so
// change a token in both, in the same commit. The remote is injected into other people's pages and can't read the
// popup's CSS variables, hence this copy; esbuild bundles it into the one self-contained overlay script.

export type ThemeName = "midnight" | "daylight" | "neon";

/** The subset of popup tokens the remote uses (plus its own corner size, `radius`). */
export interface RemoteTokens {
  bg: string;
  raised: string;
  text: string;
  muted: string;
  accent: string;
  onAccent: string;
  track: string;
  buffer: string;
  control: string;
  ok: string;
  warn: string;
  radius: string;
  titleFont: string;
}

const TITLE_FONT = "Inter, system-ui, sans-serif"; // not `inherit`: invalid inside the `font` shorthand

export const THEME_TOKENS: Record<ThemeName, RemoteTokens> = {
  midnight: {
    bg: "#151927",
    raised: "#1c2235",
    text: "#e8ebf5",
    muted: "#8a91a8",
    accent: "#7aa2ff",
    onAccent: "#0b0d14",
    track: "#2b3352",
    buffer: "#3a4466",
    control: "#2f3756",
    ok: "#48d597",
    warn: "#ffcf6b",
    radius: "14px",
    titleFont: TITLE_FONT,
  },
  daylight: {
    bg: "#ffffff",
    raised: "#f5f7fb",
    text: "#14161c",
    muted: "#5d6577",
    accent: "#2f6bff",
    onAccent: "#ffffff",
    track: "#e4e8f1",
    buffer: "#cfd6e6",
    control: "#d5dae6",
    ok: "#1f9d63",
    warn: "#b7791f",
    radius: "14px",
    titleFont: TITLE_FONT,
  },
  neon: {
    bg: "#120f1c",
    raised: "#1b1530",
    text: "#e8ebf5",
    muted: "#8a91a8",
    accent: "#ff4fd8",
    onAccent: "#07060b",
    track: "#35295a",
    buffer: "#4a3a7a",
    control: "#35295a",
    ok: "#3cf2c8",
    warn: "#ffe14d",
    radius: "22px",
    titleFont: '"Space Grotesk", ui-rounded, system-ui, sans-serif',
  },
};

/** The CSS custom property each token is written to: the popup's name for it (`--radius` is the remote's own). */
export const TOKEN_VARS: readonly (readonly [keyof RemoteTokens, string])[] = [
  ["bg", "--bg"],
  ["raised", "--raised"],
  ["text", "--text"],
  ["muted", "--muted"],
  ["accent", "--accent"],
  ["onAccent", "--on-accent"],
  ["track", "--track"],
  ["buffer", "--track-buffer"],
  ["control", "--control"],
  ["ok", "--ok"],
  ["warn", "--warn"],
  ["radius", "--radius"],
  ["titleFont", "--title-font"],
];
