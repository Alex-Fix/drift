import { describe, expect, it } from "vitest";
import { LADDER } from "../src/capture/ladder";
import { resizedChoice } from "../src/capture/pipeline";

const rung = LADDER[2]; // H.264 1080p60
const size = { width: 1000, height: 300 };

describe("resizedChoice", () => {
  it("keeps the current rung when the encoder supports the new size", async () => {
    if (rung === undefined) throw new Error("ladder changed");
    const choice = await resizedChoice(size, 30, rung, "no-preference", () => Promise.resolve(true));
    expect(choice?.rung).toBe(rung);
    expect(choice?.config).toMatchObject({ width: 1000, height: 300, hardwareAcceleration: "no-preference" });
  });

  it("steps down to a lower rung when the new size is not supported on the current one", async () => {
    if (rung === undefined) throw new Error("ladder changed");
    const choice = await resizedChoice(size, 30, rung, "no-preference", (config) =>
      Promise.resolve(config.codec !== rung.codecString),
    );
    expect(choice?.rung).toBe(LADDER[3]);
  });

  it("returns undefined when no rung supports the new size", async () => {
    if (rung === undefined) throw new Error("ladder changed");
    expect(await resizedChoice(size, 30, rung, "no-preference", () => Promise.resolve(false))).toBeUndefined();
  });
});
