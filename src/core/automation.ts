import type { App, View } from './app';

export interface Distribution {
  mean: number;
  p50: number;
  p95: number;
  p99: number;
  worst: number;
}

export interface FrameStats {
  frames: number;
  /** Frames whose GPU timestamps arrived; the distributions of `gpu` and `passes` rest on these. */
  gpuSamples: number;
  /** Interval between displayed frames, ms. Without vsync this is the slower of CPU and GPU. */
  interval: Distribution;
  /** Main-thread work per frame, ms. */
  cpu: Distribution;
  /** First pass begin to last pass end, ms. Null when the scene has no GPU timer. */
  gpu: Distribution | null;
  /** Per pass. Tile GPUs overlap passes, so these can add up to more than `gpu`. */
  passes: Record<string, Distribution>;
  triangles: number;
}

const distribution = (samples: number[]): Distribution => {
  const sorted = samples.toSorted((a, b) => a - b);
  const at = (q: number): number => sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))] ?? 0;
  return { mean: samples.reduce((a, b) => a + b, 0) / Math.max(1, samples.length), p50: at(0.5), p95: at(0.95), p99: at(0.99), worst: at(1) };
};

/** Remote control used by `tools/`. Only installed with `?auto=1`. */
export interface FlowAutomation {
  views(): View[];
  randomViews(count: number, seed: number): View[];
  setView(view: View | null): void;
  /** Stops the live loop and advances `seconds`, drawing `frames` evenly spaced frames. */
  advance(seconds: number, frames: number): Promise<void>;
  /** Resumes the live loop. */
  play(): void;
  input(frame: unknown): void;
  state(): unknown;
  measure(seconds: number): Promise<FrameStats>;
}

declare global {
  interface Window {
    __flow?: FlowAutomation;
  }
}

export function installAutomation(app: App): void {
  const scene = app.active;
  window.__flow = {
    views: () => scene.views?.() ?? [],
    randomViews: (count, seed) => {
      if (!scene.randomViews) throw new Error('This scene has no randomViews()');
      return scene.randomViews(count, seed);
    },
    setView: (view) => {
      app.viewOverride = view;
    },
    advance: async (seconds, frames) => {
      app.loop.stop();
      for (let i = 0; i < frames; i++) {
        app.loop.advance(seconds / frames);
        // Yield to the browser so the frame is really submitted and presented.
        await new Promise((resolve) => requestAnimationFrame(resolve));
      }
    },
    play: () => app.loop.start(),
    input: (frame) => scene.input?.(frame),
    state: () => scene.state?.() ?? null,
    measure: async (seconds) => {
      const interval: number[] = [];
      const cpu: number[] = [];
      const gpu: number[] = [];
      const passes: Record<string, number[]> = {};
      const timer = scene.gpuTimer?.();
      if (timer) {
        // Start with an empty queue: warm-up frames may still be waiting on the GPU.
        app.loop.stop();
        await timer.settled();
        await timer.settled();
        app.loop.pace = () => timer.settled();
      }
      app.loop.start();
      app.loop.onFrameTime = (s) => interval.push(s * 1000);
      app.loop.onWork = (s) => cpu.push(s * 1000);
      if (timer) {
        timer.onTimings = (list, frameMs) => {
          gpu.push(frameMs);
          for (const p of list) (passes[p.name] ??= []).push(p.ms);
        };
      }
      await new Promise((resolve) => setTimeout(resolve, seconds * 1000));
      app.loop.onFrameTime = app.loop.onWork = null;
      app.loop.pace = null;
      // Re-arm the plain loop: the paced one ends with its last awaited frame.
      app.loop.stop();
      app.loop.start();
      if (timer) timer.onTimings = null;
      interval.shift();
      if (timer && gpu.length < interval.length / 2) throw new Error(`Only ${gpu.length} GPU timings for ${interval.length} frames; the measurement would not be representative`);
      if (interval.length === 0) throw new Error('No frames were displayed while measuring');
      return {
        frames: interval.length,
        gpuSamples: gpu.length,
        interval: distribution(interval),
        cpu: distribution(cpu),
        gpu: gpu.length ? distribution(gpu) : null,
        passes: Object.fromEntries(Object.entries(passes).map(([k, v]) => [k, distribution(v)])),
        triangles: timer?.drawnTriangles() ?? app.renderer.info.render.triangles,
      };
    },
  };
}
