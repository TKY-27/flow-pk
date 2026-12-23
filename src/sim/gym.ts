import * as M from '../core/exact';
import { Rng } from '../core/rng';
import type { Rod, TriMesh } from './collision';
import type { InputFrame, Verb } from './contract';
import { add, mul, norm, cross, sub, v3, type V3 } from './vec';

/** Greybox geometry for the movement test bed. Pure data: usable in Node, in the browser and in tests. */
export interface Gym {
  mesh: TriMesh;
  rods: Rod[];
}

/** Surface ids from pipeline/materials.toml used here. */
export const MAT = { render: 0, precast: 2, concrete: 3, gravel: 5, membrane: 6, asphalt: 9, tile: 12, steel: 15, galvanised: 14, wood: 21, glass: 28, brick: 33 } as const;

export class GymBuilder {
  readonly positions: number[] = [];
  readonly indices: number[] = [];
  readonly surfaces: number[] = [];
  readonly rods: Rod[] = [];

  quad(a: V3, b: V3, c: V3, d: V3, surface: number): void {
    const n = this.positions.length / 3;
    for (const p of [a, b, c, d]) this.positions.push(p.x, p.y, p.z);
    this.indices.push(n, n + 1, n + 2, n, n + 2, n + 3);
    this.surfaces.push(surface, surface);
  }

  /** Box from its centre and half extents, turned by yaw and then tilted about its own side axis. */
  box(centre: V3, half: V3, surface: number = MAT.precast, yaw = 0, tilt = 0, bank = 0): void {
    const cy = M.cos(yaw), sy = M.sin(yaw), ct = M.cos(tilt), st = M.sin(tilt), cb = M.cos(bank), sb = M.sin(bank);
    const at = (x: number, y: number, z: number): V3 => {
      const x1 = x * cb - y * sb, y1 = x * sb + y * cb;
      const y2 = y1 * ct - z * st, z2 = y1 * st + z * ct;
      return { x: centre.x + x1 * cy + z2 * sy, y: centre.y + y2, z: centre.z - x1 * sy + z2 * cy };
    };
    const { x, y, z } = half;
    const c = [at(-x, -y, -z), at(x, -y, -z), at(x, -y, z), at(-x, -y, z), at(-x, y, -z), at(x, y, -z), at(x, y, z), at(-x, y, z)] as const;
    this.quad(c[0], c[1], c[2], c[3], surface);
    this.quad(c[7], c[6], c[5], c[4], surface);
    this.quad(c[0], c[4], c[5], c[1], surface);
    this.quad(c[1], c[5], c[6], c[2], surface);
    this.quad(c[2], c[6], c[7], c[3], surface);
    this.quad(c[3], c[7], c[4], c[0], surface);
  }

  /** Box given by its extents: x0..x1, y0..y1, z0..z1. */
  block(x0: number, x1: number, y0: number, y1: number, z0: number, z1: number, surface: number = MAT.precast): void {
    this.box(v3((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), v3(Math.abs(x1 - x0) / 2, Math.abs(y1 - y0) / 2, Math.abs(z1 - z0) / 2), surface);
  }

  /** Round member with its analytic segment, as the city exporter produces. */
  pipe(a: V3, b: V3, radius: number, surface: number = MAT.steel, sides = 10): void {
    const d = norm(sub(b, a));
    const u = norm(cross(d, Math.abs(d.y) > 0.9 ? v3(1, 0, 0) : v3(0, 1, 0)));
    const w = cross(d, u);
    const ring = (p: V3, i: number): V3 => {
      const t = (i / sides) * 2 * Math.PI;
      return add(p, add(mul(u, M.cos(t) * radius), mul(w, M.sin(t) * radius)));
    };
    for (let i = 0; i < sides; i++) this.quad(ring(a, i), ring(b, i), ring(b, i + 1), ring(a, i + 1), surface);
    this.rods.push({ a: { ...a }, b: { ...b }, radius, surface });
  }

  stairs(x0: number, x1: number, z: number, y: number, count: number, rise: number, run: number, surface: number = MAT.concrete): void {
    for (let i = 0; i < count; i++) this.block(x0, x1, y, y + rise * (i + 1), z - run * i, z - run * count - 0.001, surface);
  }

  /** Rungs up to `height`; the rails go on a metre as a handhold, as they do on roofs. */
  ladder(foot: V3, out: V3, height: number, surface: number = MAT.galvanised): void {
    const side = norm(cross(v3(0, 1, 0), out));
    for (const s of [-0.22, 0.22]) this.pipe(add(foot, mul(side, s)), add(add(foot, mul(side, s)), v3(0, height + 1, 0)), 0.022, surface, 6);
    for (let y = 0.3; y < height + 0.05; y += 0.3) {
      const c = add(foot, v3(0, y, 0));
      this.pipe(add(c, mul(side, -0.22)), add(c, mul(side, 0.22)), 0.015, surface, 6);
    }
  }

  build(): Gym {
    return { mesh: { positions: this.positions, indices: this.indices, surfaces: this.surfaces }, rods: this.rods };
  }
}

/** Input change once the runner has travelled `at` metres along the lane, or after `t` seconds. */
export interface Cue {
  at?: number;
  t?: number;
  input: Partial<InputFrame>;
}

/** One situation: geometry on its own lane, run towards −Z from the lane's origin, with inputs that a player would give. */
export interface Situation {
  name: string;
  /** Feet position. */
  spawn: V3;
  yaw?: number;
  seconds: number;
  cues: Cue[];
  /** Verbs that must appear, in this order. */
  expect: Verb[];
}

const GO = { moveY: 1, sprint: true } as const;
const JOG = { moveY: 1 } as const;

/** The hand-built gym: one lane per verb. */
export function buildGym(): Gym & { situations: Situation[] } {
  const g = new GymBuilder();
  const situations: Situation[] = [];
  let x = 0;
  const lane = (name: string, expect: Verb[], seconds: number, make: (x: number) => { cues: Cue[]; y?: number; z?: number; dx?: number; yaw?: number; floor?: [number, number][] | null }): void => {
    const made = make(x);
    const y = made.y ?? 0;
    for (const [from, to] of made.floor === null ? [] : (made.floor ?? [[2, -34]])) g.block(x - 3, x + 3, -0.6, 0, from, to, MAT.membrane);
    situations.push({ name, expect, seconds, cues: made.cues, spawn: v3(x + (made.dx ?? 0), y, made.z ?? 0), yaw: made.yaw });
    x += 9;
  };

  lane('sprint', ['run', 'sprint'], 5, () => ({ cues: [{ input: GO }, { t: 3.5, input: { moveY: 0, sprint: false } }] }));
  // Long enough to measure the head of a steady run with tools/reference/motion.
  lane('steady-run', ['run'], 9, () => ({ floor: [[2, -60]], cues: [{ input: JOG }] }));
  lane('steps', ['sprint'], 6, (c) => {
    g.stairs(c - 2, c + 2, -9, 0, 9, 0.17, 0.3);
    g.block(c - 2, c + 2, 0, 1.53, -11.7, -16);
    for (let i = 0; i < 9; i++) g.block(c - 2, c + 2, 0, 1.53 - 0.17 * (i + 1), -16 - 0.3 * i, -16.3 - 0.3 * i, MAT.concrete);
    g.block(c - 2, c + 2, 0, 0.36, -22, -24);
    return { cues: [{ input: GO }] };
  });
  lane('slope', ['sprint'], 6, (c) => {
    g.box(v3(c, 0.9, -10), v3(2, 0.1, 4), MAT.concrete, 0, 0.28);
    g.block(c - 2, c + 2, 0, 2.1, -13.8, -17, MAT.concrete);
    g.box(v3(c, 0.9, -20.8), v3(2, 0.1, 4), MAT.concrete, 0, -0.28);
    return { cues: [{ input: GO }] };
  });
  lane('gap', ['jump', 'land'], 4.5, () => ({ floor: [[2, -11], [-15.2, -34]], cues: [{ input: GO }, { at: 9.4, input: { jump: true } }, { at: 13, input: { jump: false } }] }));
  lane('far-gap-drop', ['jump', 'land'], 5, (c) => {
    g.block(c - 3, c + 3, -4, -1.6, -17.2, -34);
    return { floor: [[2, -11]], cues: [{ input: GO }, { at: 9.4, input: { jump: true } }, { at: 13, input: { jump: false } }] };
  });
  lane('standing-jump', ['standing-jump'], 3, () => ({ floor: [[2, -0.6], [-2.7, -10]], cues: [{ t: 0.5, input: { ...JOG, jump: true } }, { t: 1, input: { moveY: 0, jump: false } }] }));
  lane('precision', ['precision'], 4, (c) => {
    g.block(c - 1.5, c + 1.5, -2, 0.1, -9.2, -9.5, MAT.brick);
    return { floor: [[2, -6], [-14, -20]], cues: [{ input: JOG }, { at: 4.1, input: { jump: true } }, { at: 6.6, input: { moveY: 0, jump: false } }] };
  });
  lane('strides', ['stride'], 4.5, (c) => {
    for (let i = 0; i < 4; i++) g.block(c - 0.8, c + 0.8, -2, 0, -10.6 - i * 3, -11.4 - i * 3, MAT.concrete);
    return { floor: [[2, -8], [-22.4, -34]], cues: [{ input: { ...GO } }, { at: 6.4, input: { jump: true } }, { at: 21, input: { jump: false } }] };
  });
  lane('step-vault', ['step-vault'], 3.5, (c) => {
    g.block(c - 2, c + 2, 0, 0.62, -9, -9.4);
    return { cues: [{ input: GO }, { at: 6.6, input: { jump: true } }, { at: 9.5, input: { jump: false } }] };
  });
  lane('speed-vault', ['speed-vault'], 3.5, (c) => {
    g.block(c - 2, c + 2, 0, 0.95, -6, -6.25, MAT.brick);
    return { cues: [{ input: GO }, { at: 3.7, input: { jump: true } }, { at: 6.5, input: { jump: false } }] };
  });
  lane('rail-vault', ['speed-vault'], 3.5, (c) => {
    g.pipe(v3(c - 2, 1, -6), v3(c + 2, 1, -6), 0.024);
    for (const s of [-2, 0, 2]) g.pipe(v3(c + s, 0, -6), v3(c + s, 1, -6), 0.02);
    return { dx: 0.8, cues: [{ input: GO }, { at: 3.7, input: { jump: true } }, { at: 6.5, input: { jump: false } }] };
  });
  lane('kong', ['kong'], 4, (c) => {
    g.block(c - 2, c + 2, 0, 1.05, -10, -11.2, MAT.concrete);
    return { cues: [{ input: GO }, { at: 7.2, input: { jump: true } }, { at: 11, input: { jump: false } }] };
  });
  lane('dash-vault', ['dash-vault'], 4, (c) => {
    g.block(c - 2, c + 2, 0, 1, -16, -16.2, MAT.concrete);
    return { cues: [{ input: GO }, { at: 13, input: { jump: true } }, { at: 16.6, input: { jump: false } }] };
  });
  lane('lazy-vault', ['lazy-vault'], 4, (c) => {
    g.box(v3(c + 0.6, 0.5, -8), v3(3.4, 0.5, 0.12), MAT.steel, 0.8);
    return { dx: -0.6, cues: [{ input: JOG }, { at: 5.6, input: { jump: true } }, { at: 9, input: { jump: false } }] };
  });
  lane('mantle', ['mantle'], 4, (c) => {
    g.block(c - 2, c + 2, 0, 1.75, -7, -14, MAT.concrete);
    return { cues: [{ input: JOG }, { at: 5, input: { jump: true } }, { at: 7.4, input: { jump: false } }] };
  });
  lane('wall-climb', ['wall-climb'], 5, (c) => {
    g.block(c - 2, c + 2, 0, 3, -9, -16, MAT.render);
    return { cues: [{ input: GO }, { at: 6.4, input: { jump: true } }, { t: 3.4, input: { moveY: 0, jump: false } }] };
  });
  lane('wall-run', ['wall-run'], 5, (c) => {
    g.block(c + 1.4, c + 1.8, -2, 5, -8, -20, MAT.render);
    return { dx: -1.3, yaw: -0.2, floor: [[2, -9], [-14.2, -34]], cues: [{ input: { ...GO, yaw: -0.2 } }, { at: 6.6, input: { jump: true } }, { at: 9, input: { jump: false } }, { at: 11, input: { yaw: 0 } }] };
  });
  lane('wall-kick', ['wall-run', 'wall-kick'], 5, (c) => {
    g.block(c + 1.4, c + 1.8, -3, 5, -8, -18, MAT.render);
    g.block(c - 6, c - 1.9, -1, 0.7, -12, -20, MAT.concrete);
    return { dx: -1.3, yaw: -0.2, floor: [[2, -9]], cues: [{ input: { ...GO, yaw: -0.2 } }, { at: 6.6, input: { jump: true } }, { at: 9.6, input: { jump: false } }, { at: 10, input: { yaw: 0.6 } }, { at: 11.2, input: { jump: true } }, { at: 12.4, input: { jump: false } }] };
  });
  x += 5;
  lane('cat-leap', ['cat-leap', 'climb-up'], 6, (c) => {
    g.block(c - 2, c + 2, -4, 1.1, -11.4, -20, MAT.precast);
    return { floor: [[2, -8]], cues: [{ input: { ...JOG } }, { at: 6.9, input: { jump: true } }, { at: 9.5, input: { jump: false, moveY: 0 } }, { t: 4, input: { jump: true, moveY: 1 } }, { t: 4.3, input: { jump: false } }] };
  });
  lane('shimmy-corner', ['wall-climb', 'shimmy', 'corner'], 9, (c) => {
    g.block(c - 1.2, c + 1.2, 0, 2.8, -4, -7, MAT.concrete);
    g.block(c - 1.2, c + 1.2, 4.0, 4.3, -4.0, -7, MAT.concrete);
    return { cues: [{ input: JOG }, { at: 2.4, input: { jump: true } }, { t: 1.6, input: { jump: false, moveY: 0 } }, { t: 2.4, input: { moveX: 1 } }] };
  });
  lane('slide', ['slide'], 4.5, (c) => {
    g.block(c - 2, c + 2, 1.05, 3, -11, -11.6, MAT.concrete);
    return { cues: [{ input: GO }, { at: 8.6, input: { crouch: true } }, { at: 12.4, input: { crouch: false } }] };
  });
  lane('bar-swing', ['swing', 'jump'], 5, (c) => {
    g.pipe(v3(c - 1.6, 2.45, -9.2), v3(c + 1.6, 2.45, -9.2), 0.022);
    for (const s of [-1.6, 1.6]) g.pipe(v3(c + s, -1, -9.2), v3(c + s, 2.45, -9.2), 0.04);
    return { floor: [[2, -7.6], [-12.4, -30]], cues: [{ input: { ...JOG } }, { at: 5.6, input: { jump: true } }, { at: 9, input: { jump: false } }, { at: 9.9, input: { jump: true } }, { at: 11, input: { jump: false } }] };
  });
  lane('balance', ['balance'], 6, (c) => {
    g.block(c - 0.06, c + 0.06, -0.3, 0, -4, -14, MAT.steel);
    return { floor: [[2, -4], [-14, -20]], cues: [{ input: { moveY: 0.75 } }] };
  });
  lane('zipline', ['zipline'], 6, (c) => {
    g.pipe(v3(c, 5.6, -5.4), v3(c, 2.6, -25), 0.012, MAT.steel, 6);
    g.block(c - 2, c + 2, 0, 3, 1.5, -5, MAT.concrete);
    return { y: 3, cues: [{ input: JOG }, { at: 3.2, input: { jump: true } }, { at: 5, input: { jump: false } }] };
  });
  lane('drop-roll', ['drop', 'roll'], 4, (c) => {
    g.block(c - 2, c + 2, 0, 3.6, 1.5, -5, MAT.concrete);
    return { y: 3.6, cues: [{ input: GO }, { t: 1.75, input: { crouch: true } }, { t: 2.4, input: { crouch: false } }] };
  });
  lane('hard-landing', ['fall', 'hard-landing'], 5, (c) => {
    g.block(c - 2, c + 2, 0, 4.4, 1.5, -5, MAT.concrete);
    return { y: 4.4, cues: [{ input: GO }] };
  });
  lane('ladder', ['ladder', 'climb-up'], 7, (c) => {
    g.block(c - 2, c + 2, 0, 4, -4, -9, MAT.render);
    g.ladder(v3(c, 0, -3.8), v3(0, 0, 1), 3.9);
    return { cues: [{ input: JOG }, { at: 2.2, input: { jump: true } }, { at: 3, input: { jump: false } }] };
  });
  // Nobody has to press anything to keep the head off a scaffold deck.
  lane('duck', ['sprint', 'crouch', 'sprint'], 5, (c) => {
    g.block(c - 2, c + 2, 1.32, 1.4, -10, -13, MAT.wood);
    return { cues: [{ input: GO }] };
  });
  lane('underbar', ['underbar'], 4, (c) => {
    g.block(c - 2, c + 2, 0, 0.7, -8, -8.12, MAT.brick);
    g.pipe(v3(c - 2, 1.58, -8.06), v3(c + 2, 1.58, -8.06), 0.024);
    for (const s of [-2, 2]) g.pipe(v3(c + s, 0, -8.06), v3(c + s, 1.58, -8.06), 0.03);
    return { cues: [{ input: GO }, { at: 5.6, input: { jump: true } }, { at: 8.6, input: { jump: false } }] };
  });
  lane('lower', ['lower', 'hang', 'drop'], 7, (c) => {
    g.block(c - 2, c + 2, 0, 3.2, 1.5, -4, MAT.concrete);
    return { y: 3.2, cues: [{ input: JOG }, { t: 2.4, input: { moveY: 0, crouch: true } }, { t: 2.6, input: { crouch: false } }, { t: 5.4, input: { crouch: true } }, { t: 5.6, input: { crouch: false } }] };
  });
  lane('pipe', ['pipe', 'climb-up'], 11, (c) => {
    g.block(c - 2, c + 2, 0, 5, -5, -9, MAT.render);
    g.pipe(v3(c, 0, -4.91), v3(c, 4.98, -4.91), 0.045, MAT.galvanised);
    return { cues: [{ input: JOG }, { at: 3.2, input: { jump: true } }, { at: 4.4, input: { jump: false } }] };
  });
  lane('level-pipe', ['hand-over-hand', 'drop'], 11, (c) => {
    g.pipe(v3(c, 2.5, -5), v3(c, 2.5, -12), 0.04, MAT.galvanised);
    g.block(c - 1, c + 1, 2.4, 6, -12, -12.3, MAT.concrete);
    return { floor: [[2, -5.6], [-10.8, -20]], cues: [{ input: { ...JOG, pitch: 0.2 } }, { at: 4.2, input: { jump: true } }, { at: 6, input: { jump: false } }, { at: 11, input: { crouch: true } }] };
  });
  lane('back-fall', ['fall', 'back-fall', 'stand'], 6, (c) => {
    g.block(c - 2, c + 2, 0, 5.2, 1.5, -1, MAT.concrete);
    return { y: 5.2, cues: [{ input: { moveY: 0.45, sprint: true } }, { at: 1.3, input: { moveY: 0, sprint: false } }] };
  });
  lane('balcony', ['lower', 'hang', 'drop', 'land'], 7, (c) => {
    // Two balconies one above the other, a railing on each.
    for (const y of [6.4, 3.4]) {
      g.block(c - 2, c + 2, y - 0.22, y, 1.8, 0, MAT.concrete);
      for (const h of [0.52, 1.05]) g.pipe(v3(c - 2, y + h, 0.05), v3(c + 2, y + h, 0.05), 0.02);
    }
    g.block(c - 2, c + 2, 0, 9.2, 4, 1.8, MAT.render);
    return { y: 6.4, z: 1, cues: [{ input: { moveY: 0.5 } }, { t: 0.5, input: { crouch: true } }, { t: 0.7, input: { crouch: false, moveY: 0 } }, { t: 3.6, input: { crouch: true } }, { t: 3.75, input: { crouch: false } }] };
  });
  return { ...g.build(), situations };
}

/**
 * A yard nobody tuned against: irregular blocks, slopes, broken walls, pipes, stairs and ladders dropped on
 * platforms of different heights with gaps between them, all from one seed.
 */
export function buildRandomGym(seed: number, size = 60): Gym & { spawn: V3 } {
  const rng = new Rng(seed);
  const g = new GymBuilder();
  const mats = Object.values(MAT);
  const mat = (): number => rng.pick(mats);
  const cell = 10;
  const n = Math.floor(size / cell);
  const height: number[][] = [];
  for (let i = 0; i < n; i++) {
    height.push([]);
    for (let j = 0; j < n; j++) {
      const before = j > 0 ? (height[i]![j - 1] as number) : i > 0 ? (height[i - 1]![j] as number) : 0;
      const h = before + rng.pick([0, 0, 0.3, -0.35, 0.9, -1, 1.7, -1.9, 2.6, -2.8]) * rng.range(0.8, 1.2);
      height[i]!.push(Math.max(-3, Math.min(7, h)));
    }
  }
  height[0]![0] = 0;
  const x0 = -size / 2;
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < n; j++) {
      const y = height[i]![j] as number;
      const gap = (): number => rng.pick([0, 0, 0.4, 1.2, 2.2]) * rng.next();
      const ax = x0 + i * cell + gap(), bx = x0 + (i + 1) * cell - gap();
      const az = x0 + j * cell + gap(), bz = x0 + (j + 1) * cell - gap();
      g.box(v3((ax + bx) / 2, y - 4, (az + bz) / 2), v3((bx - ax) / 2, 4, (bz - az) / 2), mat(), i + j === 0 ? 0 : rng.range(-0.04, 0.04));
      if (i + j === 0) continue;
      const at = (): V3 => v3(rng.range(ax + 0.6, bx - 0.6), y, rng.range(az + 0.6, bz - 0.6));
      for (let k = rng.int(1, 4); k > 0; k--) {
        const p = at();
        const yaw = rng.range(0, Math.PI);
        switch (rng.int(0, 7)) {
          case 0:
          case 1: {
            const h = v3(rng.range(0.1, 1.8), rng.range(0.1, 1.5), rng.range(0.1, 1.8));
            g.box({ ...p, y: p.y + h.y * rng.range(0.5, 1) }, h, mat(), yaw, rng.next() < 0.3 ? rng.range(-0.3, 0.3) : 0, rng.next() < 0.2 ? rng.range(-0.2, 0.2) : 0);
            break;
          }
          case 2:
            g.box({ ...p, y: p.y + 0.4 }, v3(rng.range(0.8, 2.5), 0.12, rng.range(1.5, 3)), mat(), yaw, rng.range(-0.5, 0.5));
            break;
          case 3: {
            // A wall broken into uneven stumps, some with holes under or through them.
            const dir = v3(M.cos(yaw), 0, -M.sin(yaw));
            for (let s = -3; s <= 3; s++) {
              const h = rng.range(0.4, 3.4);
              const lift = rng.next() < 0.2 ? rng.range(0.5, 1.2) : 0;
              g.box({ ...add(p, mul(dir, s * 0.62)), y: p.y + lift + h / 2 }, v3(0.31, h / 2, rng.range(0.08, 0.22)), MAT.brick, yaw, rng.range(-0.05, 0.05));
            }
            break;
          }
          case 4: {
            const dir = v3(M.cos(yaw), 0, -M.sin(yaw));
            const h = rng.range(0.5, 2.9);
            const l = rng.range(1, 3);
            const a = add(p, add(mul(dir, -l), v3(0, h, 0)));
            const b = add(p, add(mul(dir, l), v3(0, h + rng.range(-0.3, 0.3), 0)));
            g.pipe(a, b, rng.range(0.018, 0.09));
            g.pipe({ ...a, y }, a, 0.03);
            g.pipe({ ...b, y }, b, 0.03);
            break;
          }
          case 5: {
            const steps = rng.int(3, 9);
            const rise = rng.range(0.13, 0.24);
            const run = rng.range(0.24, 0.36);
            const dir = v3(M.cos(yaw), 0, -M.sin(yaw));
            for (let s = 0; s < steps; s++) g.box({ ...add(p, mul(dir, s * run)), y: p.y + (rise * (s + 1)) / 2 }, v3(run / 2 + 0.001, (rise * (s + 1)) / 2, 0.8), MAT.concrete, yaw);
            break;
          }
          case 6: {
            const h = rng.range(2, 4.5);
            const half = v3(rng.range(0.8, 1.6), h / 2, rng.range(0.8, 1.6));
            g.box({ ...p, y: p.y + h / 2 }, half, mat(), 0);
            if (rng.next() < 0.6) g.ladder(v3(p.x, p.y, p.z + half.z + 0.2), v3(0, 0, 1), h - 0.05);
            break;
          }
          default: {
            // Scatter: bricks, kerbs and offcuts that a foot can clip.
            for (let s = 0; s < 6; s++) {
              const h = v3(rng.range(0.03, 0.3), rng.range(0.02, 0.2), rng.range(0.03, 0.3));
              g.box({ x: p.x + rng.range(-1.2, 1.2), y: p.y + h.y * 0.8, z: p.z + rng.range(-1.2, 1.2) }, h, mat(), rng.range(0, 3), rng.range(-0.2, 0.2));
            }
          }
        }
      }
    }
  }
  // A catch floor well below, so a fall ends.
  g.block(-size, size, -14, -13, -size, size, MAT.asphalt);
  return { ...g.build(), spawn: v3(x0 + cell / 2, height[0]![0] as number, x0 + cell / 2) };
}
