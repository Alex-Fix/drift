// Mid-stream step-down (design: "Quality ladder"): when too many frames are lost, move to the next rung. This
// monitor judges the frames lost here (the encoder queue is full). Frames the host drops downstream arrive as a
// step-down request from the background and skip the threshold, but not the cooldown: after any step-down the new
// rung gets time to settle before another is taken.

export class StepDownMonitor {
  private events: { at: number; dropped: boolean }[] = [];
  private quietUntil = 0;

  constructor(
    private readonly windowMs = 3000,
    private readonly threshold = 0.15, // share of frames lost in the window
    private readonly cooldownMs = 10_000,
    private readonly minFrames = 30, // don't judge on a handful of frames
  ) {}

  record(dropped: boolean, now: number): void {
    this.events.push({ at: now, dropped });
    const since = now - this.windowMs;
    while (this.events.length > 0 && (this.events[0]?.at ?? now) < since) this.events.shift();
  }

  /** True when it's time to step down; starts the cooldown. */
  due(now: number): boolean {
    if (now < this.quietUntil || this.events.length < this.minFrames) return false;
    const dropped = this.events.filter((e) => e.dropped).length;
    if (dropped / this.events.length < this.threshold) return false;
    this.stepped(now);
    return true;
  }

  /** True while the cooldown after the last step-down is still running. */
  settling(now: number): boolean {
    return now < this.quietUntil;
  }

  /** A step-down happened (here or on request): reset and wait before judging again. */
  stepped(now: number): void {
    this.events = [];
    this.quietUntil = now + this.cooldownMs;
  }
}
