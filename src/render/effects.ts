/** Short-lived effects: footfall dust, wall scrapes, bullet hits, foam. Simulated on the CPU, drawn in one instanced call. */
import { Rng } from '../core/rng';
import type { Gpu } from './gpu';

export type EffectKind = 'dust' | 'chips' | 'sparks' | 'foam' | 'smoke';
type Triple = readonly [number, number, number];

export interface Burst {
  kind: EffectKind;
  /** Runtime position of the contact. */
  pos: Triple;
  /** Surface normal at the contact; particles leave around it. */
  normal: Triple;
  /** 1 is a normal running footfall, a pistol hit, a hand scrape. */
  strength?: number;
  /** Linear colour of the material that was hit. Defaults to pale plaster dust. */
  color?: Triple;
  /** Velocity inherited from whatever caused it, m/s. */
  drift?: Triple;
}

interface Recipe {
  kind: 0 | 1 | 2;
  count: number;
  speed: [number, number];
  spread: number;
  size: [number, number];
  /** Size reached at the end of life, as a multiple. */
  grow: number;
  life: [number, number];
  alpha: number;
  gravity: number;
  drag: number;
  glow: number;
  color: Triple;
}

const RECIPES: Record<EffectKind, Recipe[]> = {
  dust: [{ kind: 0, count: 7, speed: [0.25, 0.9], spread: 0.95, size: [0.035, 0.08], grow: 4.5, life: [0.45, 1.1], alpha: 0.16, gravity: -0.05, drag: 3.2, glow: 0, color: [0.6, 0.57, 0.5] }],
  chips: [
    { kind: 1, count: 12, speed: [1.2, 4.2], spread: 0.75, size: [0.003, 0.011], grow: 1, life: [0.5, 1.1], alpha: 1, gravity: 9.8, drag: 0.4, glow: 0, color: [0.6, 0.58, 0.53] },
    { kind: 0, count: 6, speed: [0.5, 2.2], spread: 0.6, size: [0.03, 0.07], grow: 5, life: [0.5, 1.3], alpha: 0.32, gravity: 0.1, drag: 4, glow: 0, color: [0.66, 0.63, 0.57] },
  ],
  sparks: [{ kind: 2, count: 16, speed: [2.5, 9], spread: 0.7, size: [0.0018, 0.0032], grow: 0.5, life: [0.12, 0.45], alpha: 1, gravity: 9.8, drag: 0.8, glow: 42, color: [1, 0.55, 0.2] }],
  foam: [
    { kind: 0, count: 10, speed: [1.5, 5], spread: 0.8, size: [0.05, 0.12], grow: 3, life: [0.35, 0.8], alpha: 0.75, gravity: 3, drag: 3, glow: 0, color: [0.78, 0.77, 0.72] },
    { kind: 1, count: 14, speed: [2, 6], spread: 0.8, size: [0.008, 0.028], grow: 1, life: [0.6, 1.3], alpha: 1, gravity: 9.8, drag: 0.7, glow: 0, color: [0.76, 0.75, 0.7] },
  ],
  smoke: [{ kind: 0, count: 5, speed: [0.3, 1.1], spread: 0.35, size: [0.05, 0.1], grow: 7, life: [0.9, 2.4], alpha: 0.24, gravity: -0.35, drag: 1.6, glow: 0, color: [0.5, 0.5, 0.52] }],
};

const MAX = 1024;
const FLOATS = 16;

interface Particle {
  recipe: Recipe;
  x: number; y: number; z: number;
  vx: number; vy: number; vz: number;
  size: number;
  age: number;
  life: number;
  seed: number;
  turn: number;
  spin: number;
  r: number; g: number; b: number;
}

export class Effects {
  readonly buffer: GPUBuffer;
  count = 0;
  private readonly live: Particle[] = [];
  private readonly rng = new Rng(77);
  private readonly data = new Float32Array(MAX * FLOATS);

  constructor(private readonly gpu: Gpu) {
    this.buffer = gpu.buffer('particles', this.data.byteLength, GPUBufferUsage.STORAGE);
  }

  spawn(b: Burst): void {
    const { rng } = this;
    const strength = b.strength ?? 1;
    const [nx, ny, nz] = b.normal;
    for (const recipe of RECIPES[b.kind]) {
      const count = Math.max(1, Math.round(recipe.count * Math.min(3, 0.5 + strength * 0.5)));
      for (let i = 0; i < count && this.live.length < MAX; i++) {
        let dx = 0, dy = 0, dz = 0, l = 2;
        while (l > 1 || l < 1e-3) {
          dx = rng.range(-1, 1); dy = rng.range(-1, 1); dz = rng.range(-1, 1);
          l = Math.hypot(dx, dy, dz);
        }
        const speed = rng.range(...recipe.speed) * Math.sqrt(strength);
        const mix = (n: number, d: number): number => (n * (1 - recipe.spread) + (d / l) * recipe.spread) * speed;
        const out = nx * dx + ny * dy + nz * dz < 0 ? -1 : 1; // leave the surface, never enter it
        const color = b.color ?? recipe.color;
        const tone = rng.range(0.85, 1.1);
        this.live.push({
          recipe, x: b.pos[0] + nx * 0.01, y: b.pos[1] + ny * 0.01, z: b.pos[2] + nz * 0.01,
          vx: mix(nx, dx * out) + (b.drift?.[0] ?? 0) * 0.3, vy: mix(ny, dy * out) + (b.drift?.[1] ?? 0) * 0.3, vz: mix(nz, dz * out) + (b.drift?.[2] ?? 0) * 0.3,
          size: rng.range(...recipe.size), age: 0, life: rng.range(...recipe.life), seed: rng.next(), turn: rng.range(0, 6.28), spin: rng.range(-1.5, 1.5) * (recipe.kind === 1 ? 9 : 1),
          r: color[0] * tone, g: color[1] * tone, b: color[2] * tone,
        });
      }
    }
  }

  /** Advances and uploads, farthest first so soft puffs blend in order. */
  update(dt: number, eye: { x: number; y: number; z: number }): void {
    const { live, data } = this;
    for (let i = live.length - 1; i >= 0; i--) {
      const p = live[i]!;
      p.age += dt;
      if (p.age >= p.life) {
        live[i] = live[live.length - 1]!;
        live.pop();
        continue;
      }
      const slow = Math.exp(-p.recipe.drag * dt);
      p.vx *= slow; p.vz *= slow;
      p.vy = p.vy * slow - p.recipe.gravity * dt;
      p.x += p.vx * dt; p.y += p.vy * dt; p.z += p.vz * dt;
      p.turn += p.spin * dt;
    }
    this.count = live.length;
    if (!live.length) return;
    const far = (p: Particle): number => (p.x - eye.x) ** 2 + (p.y - eye.y) ** 2 + (p.z - eye.z) ** 2;
    live.sort((a, b) => far(b) - far(a));
    live.forEach((p, i) => {
      const t = p.age / p.life;
      const r = p.recipe;
      const speed = Math.hypot(p.vx, p.vy, p.vz) || 1;
      const fade = r.kind === 0 ? Math.min(1, t * 12) * (1 - t) ** 1.5 : t > 0.8 ? (1 - t) * 5 : 1;
      data.set([p.x, p.y, p.z, p.size * (1 + (r.grow - 1) * Math.sqrt(t)), p.vx / speed, p.vy / speed, p.vz / speed, r.kind === 2 ? 1 + speed * 3.5 : 0,
        p.r, p.g, p.b, r.alpha * fade, p.seed, p.turn, r.kind, r.glow * (1 - t) ** 2], i * FLOATS);
    });
    this.gpu.device.queue.writeBuffer(this.buffer, 0, data, 0, live.length * FLOATS);
  }
}
