// AAC-LC for Cast receivers: they play HLS, whose audio must be AAC. The browser's AudioEncoder makes raw frames (1024
// samples each, no ADTS header); the host adds the decoder setup (AudioSpecificConfig) itself.

export const AAC_CONFIG = {
  codec: "mp4a.40.2",
  sampleRate: 44100,
  numberOfChannels: 2,
  bitrate: 128_000,
  aac: { format: "aac" },
} as const;

/** Whether this browser can encode AAC (Chrome on some systems can't): without it, Cast mirroring has no sound. */
export async function aacSupported(): Promise<boolean> {
  try {
    if (typeof AudioEncoder === "undefined") return false;
    const result = await AudioEncoder.isConfigSupported(AAC_CONFIG);
    return result.supported === true;
  } catch {
    return false;
  }
}

/** A chunk's bytes (one AAC frame). */
export function chunkBytes(chunk: EncodedAudioChunk): Uint8Array {
  const out = new Uint8Array(chunk.byteLength);
  chunk.copyTo(out);
  return out;
}
