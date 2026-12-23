import { distH, type V3 } from '../vec';
import { FITNESS, type Stage } from './driver';
import type { NavGrid } from './grid';
import { clusters, type Link, type Mover, RUNNER, runOut, towards } from './links';
import { wantedRun } from './verify';

/** Binary heap of ids with float keys. Ties resolve by insertion, so results never depend on engine details. */
class Heap {
  private readonly key: number[] = [];
  private readonly id: number[] = [];
  get size(): number {
    return this.id.length;
  }
  clear(): void {
    this.key.length = this.id.length = 0;
  }
  push(id: number, key: number): void {
    let i = this.id.length;
    this.id.push(id);
    this.key.push(key);
    while (i > 0) {
      const up = (i - 1) >> 1;
      if (this.key[up]! <= key) break;
      this.id[i] = this.id[up]!;
      this.key[i] = this.key[up]!;
      i = up;
    }
    this.id[i] = id;
    this.key[i] = key;
  }
  pop(): number {
    const top = this.id[0]!;
    const id = this.id.pop()!;
    const key = this.key.pop()!;
    const n = this.id.length;
    if (n > 0) {
      let i = 0;
      for (;;) {
        let c = 2 * i + 1;
        if (c >= n) break;
        if (c + 1 < n && this.key[c + 1]! < this.key[c]!) c++;
        if (this.key[c]! >= key) break;
        this.id[i] = this.id[c]!;
        this.key[i] = this.key[c]!;
        i = c;
      }
      this.id[i] = id;
      this.key[i] = key;
    }
    return top;
  }
}

/** One hop of a coarse route: into `cluster`, on foot or over a link. */
export interface Hop {
  cluster: number;
  link: number;
}

/** Travel times from one place to every tile within a limit. */
export interface Flood {
  /** Seconds per cluster, Infinity when out of reach. */
  time: Float32Array;
  /** Cluster before this one, −1 at the start. */
  from: Int32Array;
  /** Reached clusters in order of time. */
  order: number[];
}

/** Personal cost of a link in seconds on top of its time: fear, a refusal, a colleague already on it. */
export type Dread = (link: number) => number;
const NO_DREAD: Dread = () => 0;
/** Factor on walking through a tile, for ground that somebody would rather not cross. */
export type Shun = (tile: number) => number;

/** Tiles walked before the way is looked at again. */
const LONG_WALK = 9;

/** Seconds of detour that avoiding one certain failure is worth: to the runner, whose risk is the end of the run, and to others over a gap and where a slip only costs time. */
const FALL = 600;
const RISK_OVER = 150;
const RISK_COST = 9;
/** Seconds of detour per metre beyond four that a gap is wide. Trials are run at full pace; tired people and beginners fall short. */
const FAR = 25;

export class NavMap {
  readonly of: Int32Array;
  readonly count: number;
  /** A central cell of each tile. */
  readonly rep: Int32Array;
  readonly centre: V3[] = [];
  /** Size of each tile in cells. */
  readonly size: Int32Array;
  /** 1 for tiles that are nothing but wall top or beam. */
  readonly beam: Uint8Array;
  /** Tiles that touch and can be walked between. */
  readonly beside: number[][] = [];
  /** Links leaving and entering each tile. */
  readonly out: number[][] = [];
  readonly into: number[][] = [];

  /** 1 for ways that end on a wall top or less than two steps before the next rim, like a leap or a climb from flight to flight of a stair. Nobody takes them to save three seconds. */
  private readonly careful: Uint8Array;
  private readonly heap = new Heap();
  private readonly cost: Float32Array;
  private readonly prev: Int32Array;
  private readonly seen: Uint32Array;
  private stamp = 0;

  constructor(
    readonly grid: NavGrid,
    readonly links: readonly Link[],
  ) {
    const { of, count } = clusters(grid);
    this.of = of;
    this.count = count;
    this.rep = new Int32Array(count).fill(-1);
    this.size = new Int32Array(count);
    this.beam = new Uint8Array(count).fill(1);
    this.cost = new Float32Array(grid.count);
    this.prev = new Int32Array(grid.count);
    this.seen = new Uint32Array(grid.count);
    const sum = Array.from({ length: count }, () => ({ x: 0, y: 0, z: 0 }));
    for (let c = 0; c < grid.count; c++) {
      const k = of[c]!;
      const p = grid.at(c);
      const s = sum[k]!;
      s.x += p.x;
      s.y += p.y;
      s.z += p.z;
      this.size[k]!++;
      if (!grid.narrow(c)) this.beam[k] = 0;
    }
    const best = new Float32Array(count).fill(Infinity);
    const touching = Array.from({ length: count }, () => new Set<number>());
    for (let c = 0; c < grid.count; c++) {
      const k = of[c]!;
      const n = this.size[k]!;
      const s = sum[k]!;
      const p = grid.at(c);
      const score = Math.hypot(p.x - s.x / n, p.z - s.z / n) + (grid.room[c] === 0 ? 1 : 0);
      if (score < best[k]!) {
        best[k] = score;
        this.rep[k] = c;
      }
      for (let d = 0; d < 8; d += 2) {
        const m = grid.next(c, d);
        if (m >= 0 && of[m] !== k) touching[k]!.add(of[m]!);
      }
    }
    for (let k = 0; k < count; k++) {
      this.beside.push([...touching[k]!].sort((a, b) => a - b));
      this.centre.push(grid.at(this.rep[k]!));
      this.out.push([]);
      this.into.push([]);
    }
    this.careful = Uint8Array.from(links, (l) => {
      if (grid.narrow(l.to)) return 1;
      const over = distH(grid.at(l.from), grid.at(l.to)) > 1.3 || (l.kind === 'climb' && l.rise > 0.5);
      return over && runOut(grid, l.to, Math.max(0, towards(grid, l.from, l.to))) < 1.5 ? 1 : 0;
    });
    links.forEach((l, i) => {
      this.out[of[l.from]!]!.push(i);
      this.into[of[l.to]!]!.push(i);
    });
  }

  /**
   * Where a body is standing or about to land. −1 when it is nowhere near a place to stand. `crossed` is the far side of the way
   * it has just come over: until it is clear of it the near side may be the closer one, and the whole crossing would begin again.
   */
  locate(p: V3, crossed: V3 | null = null): number {
    const feet = { x: p.x, y: p.y - 0.98, z: p.z };
    if (crossed && distH(feet, crossed) < 1.2 && Math.abs(feet.y - crossed.y) < 0.8) return this.grid.near(crossed, 0.5);
    const near = this.grid.near(feet, 1, 0.8, 1.2);
    return near >= 0 ? near : this.grid.near(feet, 2.5, 1.5, 6);
  }

  private walkTime(a: number, b: number, mover: Mover): number {
    const p = this.centre[a]!;
    const q = this.centre[b]!;
    const beam = this.beam[a]! || this.beam[b]! ? 3 : 1;
    // Steeper than a street is a stair: corners, short steps, and twice as long as from middle to middle.
    const steep = Math.abs(p.y - q.y) > 0.3 * distH(p, q);
    return (beam * Math.hypot(p.x - q.x, p.y - q.y, p.z - q.z)) / (FITNESS[mover].pace * (steep ? 0.25 : 0.8));
  }

  private linkTime(i: number, a: number, b: number, mover: Mover, dread: Dread): number {
    const l = this.links[i]!;
    const t = l.time[mover];
    if (t === Infinity || this.grid.shut[l.from]! > 0 || this.grid.shut[l.to]! > 0) return Infinity;
    const pace = FITNESS[mover].pace * 0.8;
    const care = this.careful[i]! * 7;
    return distH(this.centre[a]!, this.grid.at(l.from)) / pace + t + care + l.risk[mover] * (mover === RUNNER ? FALL : l.gap > 1.2 ? RISK_OVER : RISK_COST) + Math.max(0, l.gap - 4) * FAR + dread(i) + distH(this.grid.at(l.to), this.centre[b]!) / pace;
  }

  /** Coarse route between two cells as tiles and links, or null. */
  route(from: number, to: number, mover: Mover, dread: Dread = NO_DREAD, shun?: Shun): Hop[] | null {
    return this.search(from, to, mover, dread, shun)?.hops ?? null;
  }
  /** Seconds a person of this kind needs for the best way. Infinity when there is none. */
  eta(from: number, to: number, mover: Mover): number {
    return from < 0 || to < 0 ? Infinity : (this.search(from, to, mover, NO_DREAD)?.time ?? Infinity);
  }

  private search(from: number, to: number, mover: Mover, dread: Dread, shun?: Shun): { hops: Hop[]; time: number } | null {
    const a = this.of[from]!;
    const b = this.of[to]!;
    if (a === b) return { hops: [{ cluster: a, link: -1 }], time: 0 };
    const goal = this.centre[b]!;
    const best = new Float32Array(this.count).fill(Infinity);
    const via = new Int32Array(this.count).fill(-1);
    const before = new Int32Array(this.count).fill(-1);
    const done = new Uint8Array(this.count);
    // The straight line at the pace that walking is charged with. A jump can be a little quicker, so a way may be
    // a second longer than the best one, which no runner would know either.
    const guess = (k: number): number => distH(this.centre[k]!, goal) / (FITNESS[mover].pace * 0.8);
    this.heap.clear();
    best[a] = 0;
    this.heap.push(a, guess(a));
    while (this.heap.size > 0) {
      const k = this.heap.pop();
      if (done[k]) continue;
      done[k] = 1;
      if (k === b) break;
      const relax = (n: number, t: number, link: number): void => {
        const sum = best[k]! + t;
        if (sum >= best[n]!) return;
        best[n] = sum;
        via[n] = link;
        before[n] = k;
        this.heap.push(n, sum + guess(n));
      };
      for (const n of this.beside[k]!) if (!done[n]) relax(n, this.walkTime(k, n, mover) * (shun ? shun(n) : 1), -1);
      for (const i of this.out[k]!) {
        const n = this.of[this.links[i]!.to]!;
        if (!done[n]) relax(n, this.linkTime(i, k, n, mover, dread), i);
      }
    }
    if (best[b] === Infinity) return null;
    const hops: Hop[] = [];
    for (let k = b; k !== -1; k = before[k]!) hops.push({ cluster: k, link: via[k]! });
    return { hops: hops.reverse(), time: best[b]! };
  }

  /** Travel times outwards from a cell, up to `limit` seconds. */
  flood(from: number, mover: Mover, limit: number, dread: Dread = NO_DREAD): Flood {
    const time = new Float32Array(this.count).fill(Infinity);
    const prev = new Int32Array(this.count).fill(-1);
    const done = new Uint8Array(this.count);
    const order: number[] = [];
    this.heap.clear();
    time[this.of[from]!] = 0;
    this.heap.push(this.of[from]!, 0);
    while (this.heap.size > 0) {
      const k = this.heap.pop();
      if (done[k]) continue;
      done[k] = 1;
      order.push(k);
      const relax = (n: number, t: number): void => {
        const sum = time[k]! + t;
        if (sum > limit || sum >= time[n]!) return;
        time[n] = sum;
        prev[n] = k;
        this.heap.push(n, sum);
      };
      for (const n of this.beside[k]!) if (!done[n]) relax(n, this.walkTime(k, n, mover));
      for (const i of this.out[k]!) {
        const n = this.of[this.links[i]!.to]!;
        if (!done[n]) relax(n, this.linkTime(i, k, n, mover, dread));
      }
    }
    return { time, from: prev, order };
  }

  /** Shortest walk between two cells through the given tiles. */
  private walk(from: number, to: number, allowed: (cluster: number) => boolean): number[] | null {
    const { grid, cost, prev, seen, heap } = this;
    const goal = grid.at(to);
    const s = ++this.stamp;
    const guess = (c: number): number => {
      const p = grid.at(c);
      const dx = Math.abs(p.x - goal.x);
      const dz = Math.abs(p.z - goal.z);
      return (dx + dz - 0.5858 * Math.min(dx, dz)) / grid.size;
    };
    heap.clear();
    seen[from] = s;
    cost[from] = 0;
    prev[from] = -1;
    heap.push(from, guess(from));
    for (let budget = 6000; heap.size > 0 && budget > 0; budget--) {
      const c = heap.pop();
      if (c === to) {
        const cells: number[] = [];
        for (let k = to; k !== -1; k = prev[k]!) cells.push(k);
        return cells.reverse();
      }
      for (let d = 0; d < 8; d++) {
        const n = grid.next(c, d);
        if (n < 0 || !allowed(this.of[n]!)) continue;
        // Nobody runs along a rim or brushes a wall when there is room.
        const r = grid.room[n]!;
        const sum = cost[c]! + (d & 1 ? 1.4142 : 1) * (r === 0 ? (grid.narrow(n) ? 6 : 2.6) : r === 1 ? 1.25 : 1);
        if (seen[n] === s && sum >= cost[n]!) continue;
        seen[n] = s;
        cost[n] = sum;
        prev[n] = c;
        heap.push(n, sum + guess(n));
      }
    }
    return null;
  }

  /** Straightens a cell path into corners. */
  private pull(cells: number[]): Stage[] {
    const { grid } = this;
    const out: Stage[] = [];
    let i = 0;
    while (i < cells.length - 1) {
      let j = Math.min(cells.length - 1, i + 48);
      while (j > i + 1 && !grid.straight(cells[i]!, cells[j]!, Math.min(1, grid.room[cells[i]!]!, grid.room[cells[j]!]!))) j -= Math.max(1, (j - i) >> 3);
      let room = 7;
      // The ends may touch a rim; running along one is another matter.
      const skip = j - i > 8 ? 3 : 0;
      for (let k = i + skip; k <= j - skip; k++) room = Math.min(room, grid.room[cells[k]!]!);
      // A stair or a gangway: little room over its whole length.
      let wide = 0;
      for (let k = i; k <= j; k++) if (grid.room[cells[k]!]! > 1) wide++;
      out.push({ at: j < cells.length - 1 ? this.centred(cells[j]!) : grid.at(cells[j]!), cross: null, tight: room === 0 || wide * 3 < j - i, narrow: grid.narrow(cells[j]!), rim: grid.room[cells[j]!]! < 3 });
      i = j;
    }
    return out;
  }

  /** A corner to walk to, half a cell away from the rim: on a flight of stairs two cells wide that is the middle, and the next flight begins right beside it. */
  private centred(c: number): V3 {
    const { grid } = this;
    const at = grid.at(c);
    for (const d of [0, 2]) {
      const [a, b] = [grid.next(c, d), grid.next(c, d + 4)];
      if (a >= 0 === b >= 0) continue;
      const n = grid.at(Math.max(a, b));
      if (Math.abs(n.y - at.y) > 0.1) continue;
      at.x += (n.x - at.x) / 2;
      at.z += (n.z - at.z) / 2;
    }
    return at;
  }

  /** The first cells of a run-up for a link, as far back as it deserves and the ground allows. */
  private runUp(l: Link): number {
    const { grid } = this;
    const d = towards(grid, l.from, l.to);
    let c = l.from;
    if (d < 0) return c;
    const want = Math.min(l.run, wantedRun(l.gap, l.rise));
    for (let m = 0; m < want - 0.1; m += grid.size * (d & 1 ? Math.SQRT2 : 1)) {
      const n = grid.next(c, (d + 4) & 7);
      if (n < 0 || grid.next(n, (d + 2) & 7) < 0 || grid.next(n, (d + 6) & 7) < 0) break;
      c = n;
    }
    return c;
  }

  /**
   * Turns the beginning of a coarse route into stages to follow. Stops after `reach` metres or at a stair, because
   * a chase changes long before the end anyway. `done` tells whether the stages lead all the way.
   */
  stages(from: number, to: number, route: readonly Hop[], reach = 45): { stages: Stage[]; done: boolean } {
    const { grid, links } = this;
    const stages: Stage[] = [];
    let at = from;
    let far = 0;
    let i = 0;
    while (i < route.length) {
      // Everything up to the next link is one walk.
      const tiles = new Set<number>([this.of[at]!]);
      let j = i;
      while (j < route.length && (j === i || route[j]!.link < 0)) tiles.add(route[j++]!.cluster);
      // Nobody plans a long street metre by metre: go to the next corner but five and look again.
      const long = j - i > LONG_WALK;
      if (long) j = i + LONG_WALK;
      const link = !long && j < route.length ? links[route[j]!.link]! : null;
      const target = long ? this.rep[route[j - 1]!.cluster]! : link ? (link.kind === 'stair' ? link.from : this.runUp(link)) : to;
      if (at !== target) {
        const cells = this.walk(at, target, (k) => tiles.has(k)) ?? this.walk(at, target, () => true);
        if (!cells) return { stages, done: stages.length === 0 };
        for (const s of this.pull(cells)) {
          far += distH(stages[stages.length - 1]?.at ?? grid.at(at), s.at);
          stages.push(s);
        }
      }
      if (!link) return { stages, done: !long };
      stages.push({ at: grid.at(link.to), narrow: grid.narrow(link.to), cross: { kind: link.kind, off: grid.at(link.from), gap: link.gap, rise: link.rise, index: route[j]!.link, out: runOut(grid, link.to, Math.max(0, towards(grid, link.from, link.to))) } });
      at = link.to;
      far += link.gap + 2;
      if (link.kind === 'stair' || far > reach) return { stages, done: j === route.length - 1 && at === to };
      // The hop over the link is done; go on from its tile.
      i = j;
      if (i === route.length - 1) {
        if (at !== to) {
          const cells = this.walk(at, to, (k) => k === route[i]!.cluster) ?? this.walk(at, to, () => true);
          if (cells) stages.push(...this.pull(cells));
          else return { stages, done: false };
        }
        return { stages, done: true };
      }
    }
    return { stages, done: true };
  }

  /** Route and stages in one go. Null when there is no way for this kind of person. */
  way(from: number, to: number, mover: Mover, dread?: Dread, shun?: Shun, reach?: number): { stages: Stage[]; done: boolean } | null {
    if (from < 0 || to < 0) return null;
    const route = this.route(from, to, mover, dread, shun);
    return route && this.stages(from, to, route, reach);
  }

  /** Straight direction of a link, for judging it before the run-up. */
  direction(l: Link): V3 {
    const a = this.grid.at(l.from);
    const b = this.grid.at(l.to);
    const d = Math.hypot(b.x - a.x, b.z - a.z) || 1;
    return { x: (b.x - a.x) / d, y: 0, z: (b.z - a.z) / d };
  }

  /** Places reachable from `from` by this kind of person, as a mask over tiles. */
  reach(from: number, mover: Mover): Uint8Array {
    const mask = new Uint8Array(this.count);
    for (const k of this.flood(from, mover, Infinity).order) mask[k] = 1;
    return mask;
  }
}

