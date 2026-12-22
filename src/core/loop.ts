/**
 * Fixed-step loop. Simulation always advances in ticks of STEP seconds; slow motion scales
 * the time that is accumulated, never the tick, so results do not depend on frame rate.
 */
export class Loop {
  static readonly STEP = 1 / 120;
  private static readonly MAX_FRAME = 0.1;

  timeScale = 1;
  ticks = 0;
  /** Raw time between displayed frames, seconds. */
  onFrameTime: ((seconds: number) => void) | null = null;
  /** Main-thread time spent inside one frame's ticks and draw, seconds. */
  onWork: ((seconds: number) => void) | null = null;

  /**
   * Awaited after every frame while set. Without vsync the browser queues hundreds of frames ahead of the GPU, so
   * measurements use this to keep only a couple in flight.
   */
  pace: (() => Promise<void>) | null = null;

  private accumulator = 0;
  private last = 0;
  private handle = 0;

  constructor(
    private readonly tick: () => void,
    private readonly draw: (dt: number, alpha: number) => void,
  ) {}

  get running(): boolean {
    return this.handle !== 0;
  }

  start(): void {
    if (this.handle) return;
    this.last = performance.now();
    const next = (now: number): void => {
      const { pace } = this;
      if (!pace) this.handle = requestAnimationFrame(next);
      const elapsed = Math.max(0, (now - this.last) / 1000);
      this.last = now;
      this.onFrameTime?.(elapsed);
      this.advance(Math.min(elapsed, Loop.MAX_FRAME));
      if (pace) {
        void pace().then(() => {
          if (this.handle !== 0) this.handle = requestAnimationFrame(next); // 0: stopped meanwhile
        });
      }
    };
    this.handle = requestAnimationFrame(next);
  }

  stop(): void {
    cancelAnimationFrame(this.handle);
    this.handle = 0;
  }

  /** Advances by real seconds and draws once. Used by the live loop and by deterministic capture. */
  advance(seconds: number): void {
    const begin = performance.now();
    const scaled = seconds * this.timeScale;
    this.accumulator += scaled;
    // The epsilon keeps exact multiples of STEP from slipping one tick through rounding.
    while (this.accumulator >= Loop.STEP - 1e-9) {
      this.accumulator -= Loop.STEP;
      this.ticks++;
      this.tick();
    }
    this.draw(scaled, Math.max(0, this.accumulator) / Loop.STEP);
    this.onWork?.((performance.now() - begin) / 1000);
  }
}
