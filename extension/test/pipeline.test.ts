import { afterEach, describe, expect, it, vi } from "vitest";
import { Pipeline } from "../src/capture/pipeline";
import type { Choice } from "../src/capture/ladder";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Pipeline", () => {
  it("times a track from its first captured frame, not from the encoder's first output", async () => {
    let now = 1000; // ms
    vi.spyOn(performance, "now").mockImplementation(() => now);
    let emit: (() => void) | undefined;
    class Encoder {
      state = "configured";
      encodeQueueSize = 0;
      constructor(private readonly init: { output: (chunk: unknown) => void }) {}
      configure(): void {
        return undefined;
      }
      close(): void {
        return undefined;
      }
      encode(frame: { timestamp: number }): void {
        const { timestamp } = frame;
        emit = () => {
          this.init.output({ type: "key", timestamp, byteLength: 1, copyTo: () => undefined });
        };
      }
    }
    const frame = { timestamp: 5_000_000, displayWidth: 640, displayHeight: 360, close: () => undefined };
    class Processor {
      private sent = false;
      readonly readable = {
        getReader: () => ({
          read: () => {
            if (this.sent) return new Promise<never>(() => undefined);
            this.sent = true;
            now = 1010; // captured 10 ms after the start
            return Promise.resolve({ value: frame, done: false });
          },
          cancel: () => Promise.resolve(),
        }),
      };
    }
    vi.stubGlobal("VideoEncoder", Encoder);
    vi.stubGlobal("MediaStreamTrackProcessor", Processor);
    const sent: { type?: string; ts?: number }[] = [];
    const choice = {
      config: { width: 640, height: 360, framerate: 30 },
      rung: { codec: "avc1.42E01F" },
      ladder: [],
    } as unknown as Choice;
    const pipeline = new Pipeline({
      session: "s",
      choice,
      video: {} as MediaStreamTrack,
      audio: undefined,
      audioFormat: "pcm_s16",
      send: (message) => sent.push(message as { type?: string; ts?: number }),
    });
    pipeline.start();
    await vi.waitFor(() => {
      expect(emit).toBeDefined();
    });
    now = 1900; // the encoder took 890 ms to warm up
    emit?.();
    expect(sent.find((message) => message.type === "video")?.ts).toBe(10_000);
    pipeline.stop();
  });
});
