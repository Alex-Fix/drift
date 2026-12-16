import { describe, expect, it, vi } from "vitest";

const parseSpy = vi.hoisted(() => vi.fn());

vi.mock("../src/protocol", async (importOriginal) => {
  const original = await importOriginal<typeof import("../src/protocol")>();
  return { ...original, VERSION: 7, parse: parseSpy };
});

import { MirrorSessions } from "../src/background/mirror";

const S = "0123456789abcdef0123456789abcdef";

describe("MirrorSessions.accept protocol version", () => {
  it("validates media against the current protocol VERSION rather than a literal", () => {
    parseSpy.mockReturnValue({ type: "audio", session: S, ts: 0, data: "AAAA", v: 7 });
    const sessions = new MirrorSessions();
    sessions.bind(1, S);
    expect(sessions.accept(1, { type: "audio", session: S, ts: 0, data: "AAAA" })).toBeDefined();
    expect(parseSpy).toHaveBeenCalledWith(expect.objectContaining({ v: 7 }));
  });
});
