import type { CollisionWorld } from '../collision';
import { ladderNear } from '../perceive';
import { BODY, G } from '../tuning';
import { norm, v3, type V3 } from '../vec';
import { DIRS, type NavGrid, STEP_UP } from './grid';

export type LinkKind =
  | 'drop' | 'climb' | 'vault' | 'jump' | 'ladder'
  /** Inside a building, between street door and roof door. Travelled out of sight. */
  | 'stair';
export const LINK_KINDS: readonly LinkKind[] = ['drop', 'climb', 'vault', 'jump', 'ladder', 'stair'];

/** Who can move how. A table index, so costs and masks stay small. */
export type Mover = 0 | 1 | 2;
export const RUNNER = 0;
export const INTERCEPTOR = 1;
export const WARDEN = 2;

export interface Link {
  kind: LinkKind;
  /** Cells left and reached. */
  from: number;
  to: number;
  /** Horizontal distance over nothing, and height gained. */
  gap: number;
  rise: number;
  /** Straight metres available before the take-off. */
  run: number;
  /** Seconds from the start of the run-up, per mover. Infinity when nobody of that kind ever made it. */
  time: [number, number, number];
  /** Share of trials that failed, per mover. */
  risk: [number, number, number];
}

const REACH = 11;
/** Take-off speed along and up of a strong runner. */
const ALONG = 7.2;
const UP = 3.1;

/** Whether a strong runner could cross at all: a wide filter before the simulation decides. */
export function plausible(gap: number, rise: number): boolean {
  if (rise > 3.4 || rise < -5.7) return false;
  if (gap < 0.8) return true;
  const reach = (h: number): number => {
    const s = UP * UP - 2 * G * h;
    return s < 0 ? -1 : (ALONG * (UP + Math.sqrt(s))) / G + 0.5;
  };
  return rise > -5 && gap < 6 && (reach(rise) >= gap || reach(rise - 1.4) - 0.3 >= gap);
}

/** Tiles of connected cells, at most `tile` cells wide. The nodes of the coarse graph. */
export function clusters(g: NavGrid, tile = 16): { of: Int32Array; count: number } {
  const of = new Int32Array(g.count).fill(-1);
  let count = 0;
  const queue: number[] = [];
  const tileOf = (c: number): number => {
    const col = g.column[c]!;
    return Math.floor((col % g.nx) / tile) + Math.floor(Math.floor(col / g.nx) / tile) * 4096;
  };
  for (let s = 0; s < g.count; s++) {
    if (of[s]! >= 0) continue;
    const id = count++;
    const t = tileOf(s);
    of[s] = id;
    queue.length = 0;
    queue.push(s);
    for (let i = 0; i < queue.length; i++) {
      for (let d = 0; d < 8; d += 2) {
        const n = g.next(queue[i] as number, d);
        if (n < 0 || of[n]! >= 0 || tileOf(n) !== t) continue;
        of[n] = id;
        queue.push(n);
      }
    }
  }
  return { of, count };
}

/** Elbow room to both sides of a line in direction d. */
const abreast = (g: NavGrid, c: number, d: number): boolean => g.next(c, (d + 2) & 7) >= 0 && g.next(c, (d + 6) & 7) >= 0;

/** Straight walkable metres behind a cell, against direction d, never along a rim. */
function runUp(g: NavGrid, c: number, d: number, max = 14): number {
  let n = 0;
  for (let now = c; n < max; n++) {
    now = g.next(now, (d + 4) & 7);
    if (now < 0 || !abreast(g, now, d)) break;
  }
  return n * g.size * (d & 1 ? Math.SQRT2 : 1);
}

/** Wall tops as stepping stones. A trial on one must succeed every time. */
const PERCHES: boolean = true;

/** Straight walkable metres beyond a landing, for running out. */
export function runOut(g: NavGrid, c: number, d: number, max = 12): number {
  let n = 0;
  for (let now = g.next(c, d); now >= 0 && n < max; now = g.next(now, d)) n++;
  return n * g.size * (d & 1 ? Math.SQRT2 : 1);
}

export interface Candidate {
  kind: LinkKind;
  from: number;
  to: number;
  dir: number;
  gap: number;
  rise: number;
  run: number;
}

/** Looks from every rim cell for places a body could reach without walking. Geometry only; nothing here is trusted yet. */
export function candidates(world: CollisionWorld, g: NavGrid, of: Int32Array): Candidate[] {
  const found: Candidate[] = [];
  for (let c = 0; c < g.count; c++) {
    if (g.room[c]! > 0 || (!PERCHES && g.narrow(c))) continue;
    const a = g.at(c);
    for (let d = 0; d < 8; d++) {
      // Diagonals only matter where a corner is all there is; both straight neighbours missing.
      if (g.walk[c]! & (1 << d) || (d & 1 && (g.walk[c]! & (1 << (d - 1)) || g.walk[c]! & (1 << ((d + 1) & 7))))) continue;
      across(world, g, of, c, a, d, found);
      if (d & 1) continue;
      const [dx, dz] = DIRS[d] as readonly [number, number];
      const hold = ladderNear(world, { x: a.x, y: a.y + BODY.stand, z: a.z }, v3(dx, 0, dz), 0.8);
      if (!hold) continue;
      const top = hold.rungs[hold.rungs.length - 1] as V3;
      const beyond = g.near({ x: top.x - hold.out.x * 0.7, y: top.y, z: top.z - hold.out.z * 0.7 }, 0.8, 1.2, 0.6);
      if (beyond >= 0) found.push({ kind: 'ladder', from: c, to: beyond, dir: d, gap: 0, rise: g.y[beyond]! - a.y, run: runUp(g, c, d) });
    }
  }
  return thin(g, of, found);
}

/** Index into `DIRS` of the way from one cell to another. */
export function towards(g: NavGrid, from: number, to: number): number {
  const a = g.at(from);
  const b = g.at(to);
  return DIRS.findIndex(([x, z]) => x === Math.sign(Math.round((b.x - a.x) * 2)) && z === Math.sign(Math.round((b.z - a.z) * 2)));
}

/** Highest thing between two places, by dropping rays every 12 cm. */
function summit(world: CollisionWorld, a: V3, b: V3): number {
  const n = Math.ceil(Math.hypot(b.x - a.x, b.z - a.z) / 0.12);
  const from = Math.max(a.y, b.y) + 3;
  let top = -Infinity;
  for (let i = 1; i < n; i++) {
    const hit = world.raycast({ x: a.x + ((b.x - a.x) * i) / n, y: from, z: a.z + ((b.z - a.z) * i) / n }, { x: 0, y: -1, z: 0 }, 8);
    if (hit) top = Math.max(top, hit.point.y);
  }
  return top;
}

/** Up to three places straight ahead of a rim cell. */
function across(world: CollisionWorld, g: NavGrid, of: Int32Array, c: number, a: V3, d: number, found: Candidate[]): void {
  const [dx, dz] = DIRS[d] as readonly [number, number];
  const pace = g.size * (d & 1 ? Math.SQRT2 : 1);
  if (!abreast(g, c, d)) return;
  const run = runUp(g, c, d);
  let peak = a.y;
  let taken = 0;
  let last = of[c]!;
  for (let k = 1; k * pace <= REACH * g.size + 0.5 && taken < 3; k++) {
    const col = g.step(g.column[c]!, dx * k, dz * k);
    if (col < 0) return;
    const gap = (k - 1) * pace;
    // From high to low, the first surface that can be reached hides those below it.
    let best = -1;
    for (let n = g.start[col]!; n < g.start[col + 1]! && best < 0; n++) if (plausible(gap, g.y[n]! - a.y)) best = n;
    if (best < 0 || (!PERCHES && (g.narrow(best) || !abreast(g, best, d)))) continue;
    const b = g.at(best);
    const rise = b.y - a.y;
    if (of[best] === last) {
      peak = Math.max(peak, b.y);
      continue;
    }
    const over = Math.max(peak, b.y) + 0.45;
    if (!world.clear({ x: a.x, y: over, z: a.z }, { x: b.x, y: over, z: b.z })) {
      // A railing or a coping thinner than the grid. Low enough, it is part of the crossing.
      const top = summit(world, a, b);
      if (top - a.y > 1.5 || !world.clear({ x: a.x, y: top + 0.3, z: a.z }, { x: b.x, y: top + 0.3, z: b.z })) return;
      peak = Math.max(peak, top);
    }
    // Walking gets there as well: not a link.
    if (Math.abs(rise) < STEP_UP && g.straight(c, best)) return;
    const knee = Math.max(a.y, b.y) + 0.4;
    const low = !world.clear({ x: a.x, y: knee, z: a.z }, { x: b.x, y: knee, z: b.z });
    const kind: LinkKind = gap < 0.8 ? (rise > STEP_UP ? 'climb' : rise < -STEP_UP ? 'drop' : 'vault') : low && Math.abs(rise) < 0.6 && gap < 1.6 ? 'vault' : 'jump';
    found.push({ kind, from: c, to: best, dir: d, gap, rise, run });
    peak = Math.max(peak, b.y);
    last = of[best]!;
    taken++;
  }
}

/**
 * Keeps the easiest few between each pair of tiles, spread along the edge. Tiles that lie side by side on one floor offer
 * the same crossing again, so one of a kind between the same two floors is enough every SAME metres: each costs a simulation.
 */
const SAME = 6;
function thin(g: NavGrid, of: Int32Array, found: Candidate[]): Candidate[] {
  const effort = (x: Candidate): number => x.gap + Math.abs(x.rise) * 0.4 + (x.dir & 1 ? 0.8 : 0) + Math.max(0, 5 - x.run) * 0.25;
  const sorted = found.map((x, i) => ({ x, i, e: effort(x) })).sort((p, q) => p.e - q.e || p.i - q.i);
  const kept = new Map<number, V3[]>();
  const floor = clusters(g, g.nx + g.count).of;
  const alike = new Map<string, [V3, V3][]>();
  const near = (p: V3, q: V3): boolean => Math.hypot(p.x - q.x, p.z - q.z) < SAME && Math.abs(p.y - q.y) < 0.6;
  const out: Candidate[] = [];
  for (const { x } of sorted) {
    const same = `${x.kind} ${floor[x.from]} ${floor[x.to]}`;
    const ends: [V3, V3] = [g.at(x.from), g.at(x.to)];
    const others = alike.get(same) ?? [];
    if (others.some(([a, b]) => near(a, ends[0]) && near(b, ends[1]))) continue;
    const key = of[x.from]! * 1048576 + of[x.to]!;
    const list = kept.get(key) ?? [];
    const p = g.at(x.from);
    if (list.length >= 2 || list.some((q) => Math.hypot(p.x - q.x, p.z - q.z) < 4)) continue;
    list.push(p);
    kept.set(key, list);
    others.push(ends);
    alike.set(same, others);
    out.push(x);
  }
  return out;
}

export const heading = (d: number): V3 => {
  const [dx, dz] = DIRS[d] as readonly [number, number];
  return norm(v3(dx, 0, dz));
};
