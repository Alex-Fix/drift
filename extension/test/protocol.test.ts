import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { parse, ProtocolError } from "../src/protocol";

const fixtures = join(import.meta.dirname, "../../protocol/fixtures");
const load = (dir: string) =>
  readdirSync(join(fixtures, dir))
    .filter((file) => file.endsWith(".json"))
    .map((file) => ({
      name: file.slice(0, -5),
      message: JSON.parse(readFileSync(join(fixtures, dir, file), "utf8")) as unknown,
    }));

describe("shared fixtures", () => {
  it.each(load("valid"))("accepts $name unchanged", ({ message }) => {
    expect(parse(message)).toEqual(message);
  });

  it.each(load("invalid"))("rejects $name with its code", ({ name, message }) => {
    const expected = name.split("--")[0];
    expect(() => parse(message)).toThrow(expect.objectContaining({ code: expected }) as ProtocolError);
  });
});

describe("parse", () => {
  it("rejects a boolean version", () => {
    expect(() => parse({ v: true, type: "hello", id: "1" })).toThrow(ProtocolError);
  });

  it("rejects an id on an event", () => {
    expect(() =>
      parse({ v: 1, type: "stream_status", id: "1", session: "0123456789abcdef0123456789abcdef", state: "playing" }),
    ).toThrow(ProtocolError);
  });

  it("does not treat inherited properties as message types", () => {
    expect(() => parse({ v: 1, type: "toString", id: "1" })).toThrow(
      expect.objectContaining({ code: "unknown_type" }) as ProtocolError,
    );
  });
});

describe("media limits", () => {
  const session = "0123456789abcdef0123456789abcdef";
  const video = (bytes: number) => ({
    v: 1,
    type: "video",
    session,
    ts: 0,
    key: true,
    data: Buffer.alloc(bytes).toString("base64"),
  });

  it("accepts a 2 MiB video chunk and refuses one past it", () => {
    expect(() => parse(video(2 * 1024 * 1024))).not.toThrow();
    expect(() => parse(video(2 * 1024 * 1024 + 3))).toThrow(ProtocolError);
  });
});

describe("limits shared with the host", () => {
  const device = (name: string) => ({ v: 1, type: "devices", id: "1", devices: [{ id: "a", name }] });

  it("counts string length in UTF-16 units", () => {
    expect(() => parse(device("\u{1F4FA}".repeat(128)))).not.toThrow();
    expect(() => parse(device("\u{1F4FA}".repeat(129)))).toThrow(ProtocolError);
    expect(() => parse(device("a".repeat(254) + "\u{1F4FA}"))).not.toThrow();
    expect(() => parse(device("a".repeat(255) + "\u{1F4FA}"))).toThrow(ProtocolError);
  });

  it("rejects non-finite numbers", () => {
    const status = { v: 1, type: "stream_status", session: "0123456789abcdef0123456789abcdef", state: "playing" };
    for (const position of [Infinity, -Infinity, NaN])
      expect(() => parse({ ...status, position })).toThrow(ProtocolError);
  });
});
