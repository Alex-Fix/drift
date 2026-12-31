import { afterEach, describe, expect, it, vi } from "vitest";
import { findCandidates } from "../src/content/candidates";

function page(mediaKeys: object | null | undefined): void {
  const video = {
    currentSrc: "http://example.test/a.mp4",
    src: "",
    querySelectorAll: () => [],
    duration: 60,
    currentTime: 0,
    poster: "",
    paused: false,
    mediaKeys,
  };
  vi.stubGlobal("document", { title: "A page", querySelectorAll: () => [video] });
  vi.stubGlobal("location", { hostname: "example.test" });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("findCandidates", () => {
  it.each([
    ["an https page without DRM", null, false],
    ["an http page, where mediaKeys does not exist", undefined, false],
    ["a protected video", {}, true],
  ])("reports DRM rightly on %s", (_, mediaKeys, drm) => {
    page(mediaKeys);
    expect(findCandidates()[0]?.drm).toBe(drm);
  });
});
