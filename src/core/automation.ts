import type { App, View } from './app';

export interface FrameStats {
  frames: number;
  meanMs: number;
  p50Ms: number;
  p95Ms: number;
  p99Ms: number;
  worstMs: number;
  drawCalls: number;
  triangles: number;
}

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
      const samples: number[] = [];
      app.loop.start();
      app.loop.onFrameTime = (s) => samples.push(s * 1000);
      await new Promise((resolve) => setTimeout(resolve, seconds * 1000));
      app.loop.onFrameTime = null;
      samples.shift();
      if (samples.length === 0) throw new Error('No frames were displayed while measuring');
      const sorted = samples.toSorted((a, b) => a - b);
      const at = (q: number): number => sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))] as number;
      return {
        frames: samples.length,
        meanMs: samples.reduce((a, b) => a + b, 0) / samples.length,
        p50Ms: at(0.5),
        p95Ms: at(0.95),
        p99Ms: at(0.99),
        worstMs: at(1),
        drawCalls: app.renderer.info.render.drawCalls,
        triangles: app.renderer.info.render.triangles,
      };
    },
  };
}
