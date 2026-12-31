import { describe, expect, it } from "vitest";
import { keepMuted } from "../src/capture/mute";

function video(muted: boolean): HTMLMediaElement {
  const element = new EventTarget() as EventTarget & { muted: boolean };
  let value = muted;
  Object.defineProperty(element, "muted", {
    get: () => value,
    set: (next: boolean) => {
      if (next === value) return;
      value = next;
      element.dispatchEvent(new Event("volumechange"));
    },
  });
  return element as unknown as HTMLMediaElement;
}

describe("keepMuted", () => {
  it("mutes again when the player unmutes itself, until released", () => {
    const element = video(false);
    const release = keepMuted(element);
    expect(element.muted).toBe(true);
    element.muted = false; // what YouTube does after a moment
    expect(element.muted).toBe(true);
    release();
    expect(element.muted).toBe(false);
    element.muted = true;
    element.muted = false;
    expect(element.muted).toBe(false);
  });

  it("guards a video that was already muted and leaves it muted", () => {
    const element = video(true);
    const release = keepMuted(element);
    element.muted = false;
    expect(element.muted).toBe(true);
    release();
    expect(element.muted).toBe(true);
  });
});
