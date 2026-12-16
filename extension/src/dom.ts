// DOM helpers the popup and the page remote share (the remote's bundle includes its own copy of this code).
const SVG = "http://www.w3.org/2000/svg";

const TV = ["M4 4h16a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z", "M8 21h8"];

interface IconShape {
  paths: readonly string[];
  solid?: boolean;
}

export const ICONS = {
  tv: { paths: TV },
  tvWaves: { paths: [...TV, "M6 8c2-1.5 4 1.5 6 0s4 1.5 6 0"] },
  laptop: { paths: ["M5 5h14a1.5 1.5 0 0 1 1.5 1.5V16h-17V6.5A1.5 1.5 0 0 1 5 5z", "M1 19h22"] },
  check: { paths: ["M5 12l5 5 9-10"] },
  back: { paths: ["M11 7L6 12l5 5", "M18 7l-5 5 5 5"] },
  forward: { paths: ["M13 7l5 5-5 5", "M6 7l5 5-5 5"] },
  pause: { paths: ["M7 5h3v14H7z", "M14 5h3v14h-3z"], solid: true },
  play: { paths: ["M8 5.5v13l11-6.5z"], solid: true },
} as const satisfies Record<string, IconShape>;

export function icon(name: keyof typeof ICONS, size: number): SVGSVGElement {
  const shape: IconShape = ICONS[name];
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("aria-hidden", "true");
  if (shape.solid === true) svg.setAttribute("class", "solid");
  for (const d of shape.paths) {
    const path = document.createElementNS(SVG, "path");
    path.setAttribute("d", d);
    svg.append(path);
  }
  return svg;
}

export function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className: string,
  text?: string,
): HTMLElementTagNameMap[K] {
  const element = document.createElement(tag);
  element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

/** The parts of a progress bar (a range input over a drawn track): what moves as the video plays. */
export interface BarParts {
  played: HTMLElement;
  knob: HTMLElement;
  buffered: HTMLElement;
}

/** Fractions 0..1. `ahead` is how much is buffered beyond `played`; leave it out to move only the played part. */
export function showProgress(bar: BarParts, played: number, ahead?: number): void {
  bar.played.style.width = `${String(played * 100)}%`;
  bar.knob.style.left = `${String(played * 100)}%`;
  if (ahead === undefined) return;
  bar.buffered.style.left = `${String(played * 100)}%`;
  bar.buffered.style.width = `${String(ahead * 100)}%`;
}

export interface ScrubHandlers {
  /** The video's length in seconds, or undefined when it can't be sought. */
  length: () => number | undefined;
  /** Only user-made (trusted) events count: the page remote sets this so a page script can't drive the TV. */
  trustedOnly: boolean;
  /** While dragging: the moment the thumb points at. */
  preview: (position: number, length: number) => void;
  /** On release: the chosen moment, or undefined when there is nothing to send. */
  commit: (position: number | undefined) => void;
}

/** Drag or click the bar (or use the arrow keys on it) to pick a moment; it's sent when let go. */
export function bindScrub(scrub: HTMLElement, seek: HTMLInputElement, handlers: ScrubHandlers): void {
  const picked = (): number | undefined => {
    const length = handlers.length();
    return length === undefined ? undefined : (Number(seek.value) / 1000) * length;
  };
  seek.addEventListener("input", (event) => {
    const position = picked();
    const length = handlers.length();
    if ((handlers.trustedOnly && !event.isTrusted) || position === undefined || length === undefined) return;
    scrub.classList.add("dragging");
    handlers.preview(position, length);
  });
  seek.addEventListener("change", (event) => {
    scrub.classList.remove("dragging");
    handlers.commit(handlers.trustedOnly && !event.isTrusted ? undefined : picked());
  });
}
