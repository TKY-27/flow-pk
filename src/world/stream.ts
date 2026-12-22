import type { Packed, Triple, World, WorldFile } from '../render/world';
import type { V3 } from '../sim/vec';
import type { Done, Job } from './pack.worker';

/** Metres before the distance at which a level is needed that it is asked for. At a sprint, 60 m are eight seconds. */
const AHEAD = 60;
/** Small things further off than this are left out until the first view stands. */
const SMALL = 220;
const WORKERS = 3;
/** Requests under way at once, and bytes handed to the GPU per frame. */
const FLYING = 9;
const PER_FRAME = 5e6;

/** One mesh with its levels, finest first: a chunk, or all copies of one prop that stand on a chunk. */
export interface Stack {
  min: Triple;
  max: Triple;
  anchor: Triple;
  lightmap: number;
  levels: { file: string; distance: number }[];
  instances: Job['instances'];
  /** Parts in the pool per level, once there. */
  parts: ({ first: number; count: number } | null)[];
  asked: boolean[];
}

export function stacksOf(file: Pick<WorldFile, 'chunks' | 'instances' | 'props' | 'lightmaps'>): Stack[] {
  const lightmaps = Object.keys(file.lightmaps);
  const make = (min: Triple, max: Triple, anchor: Triple, lightmap: number, levels: Stack['levels'], instances: Stack['instances']): Stack =>
    ({ min, max, anchor, lightmap, levels, instances, parts: levels.map(() => null), asked: levels.map(() => false) });
  const stacks = file.chunks.map((c) => make(c.min, c.max, [0, 1, 2].map((k) => (c.min[k]! + c.max[k]!) / 2) as Triple, lightmaps.indexOf(c.lightmap), c.lods, null));
  const groups = Map.groupBy((file.instances ?? []) as (NonNullable<WorldFile['instances']>[number] & { chunk?: string })[], (i) => `${i.chunk ?? ''}/${i.prop}`);
  for (const list of groups.values()) {
    const { prop } = list[0]!;
    const lods = file.props?.[prop]?.lods;
    if (!lods) throw new Error(`world.json places unknown prop "${prop}"`);
    const of = (f: (...n: number[]) => number): Triple => [0, 1, 2].map((k) => f(...list.map((i) => i.pos[k]!))) as Triple;
    stacks.push(make(of(Math.min), of(Math.max), of(Math.min), 0, lods, list));
  }
  return stacks;
}

/** Metres from a point to the nearest side of a stack's box. */
export function away(s: Pick<Stack, 'min' | 'max'>, p: V3): number {
  const d = (v: number, lo: number, hi: number): number => Math.max(lo - v, 0, v - hi);
  return Math.hypot(d(p.x, s.min[0], s.max[0]), d(p.y, s.min[1], s.max[1]), d(p.z, s.min[2], s.max[2]));
}

/** Whether any of a stack may stand in a picture of up to 118 degrees. Generous: the box counts as a ball. */
export function inView(s: Pick<Stack, 'min' | 'max'>, view: { pos: Triple; yaw: number }): boolean {
  const x = (s.min[0] + s.max[0]) / 2 - view.pos[0];
  const z = (s.min[2] + s.max[2]) / 2 - view.pos[2];
  const d = Math.hypot(x, z);
  const r = Math.hypot(s.max[0] - s.min[0], s.max[2] - s.min[2]) / 2;
  if (d < r + 1) return true;
  const off = Math.abs(Math.atan2(-x, -z) - view.yaw) % (2 * Math.PI);
  return Math.min(off, 2 * Math.PI - off) < 1.1 + Math.asin(r / d);
}

/** Distances between which each level that has arrived is drawn, so that together they cover everything once. */
export function ranges(s: Pick<Stack, 'levels' | 'parts'>): ([number, number] | null)[] {
  const here = s.levels.map((_, i) => i).filter((i) => s.parts[i]);
  return s.levels.map((level, i) => {
    const at = here.indexOf(i);
    if (at < 0) return null;
    return [at === 0 ? 0 : level.distance, here[at + 1] === undefined ? 65535 : s.levels[here[at + 1]!]!.distance];
  });
}

/**
 * Brings the city in as it is needed: the coarsest level of every chunk and all that is near the first view before play,
 * the rest ahead of the runner. A level always arrives while a coarser one covers its place, and normally long before
 * the distance at which the two change, so nothing appears in the picture.
 */
export class Streamer {
  private readonly workers: Worker[] = [];
  private readonly jobs = new Map<number, { stack: Stack; level: number; done: () => void }>();
  private readonly arrived: { stack: Stack; level: number; parts: Packed[] }[] = [];
  private next = 1;
  private world!: World;
  private stacks: Stack[] = [];
  private base = '';
  private clock = 0;
  private wanted: { stack: Stack; level: number }[] = [];
  /** Levels that came while the camera already stood where they were due. Each one could be seen to appear. */
  late = 0;
  private failed = false;
  private grown = false;
  private settled = 0;
  private eye: V3 = { x: 0, y: 0, z: 0 };

  constructor(private readonly onError: (message: string) => void) {}

  /** Everything has at least its coarsest level. Play waits for it. */
  coarse: Promise<unknown> = Promise.resolve();

  /** The first load, in the shape of the renderer's `MeshLoader`. `eyes` are places to have complete around, `view` is the first picture. */
  readonly first = (eyes: readonly V3[], view: { pos: Triple; yaw: number }) => async (world: World, base: string, file: WorldFile, onProgress?: (done: number, total: number) => void): Promise<void> => {
    this.world = world;
    this.base = base;
    world.open(file);
    this.stacks = stacksOf(file);
    this.workers.push(...Array.from({ length: WORKERS }, () => new Worker(new URL('./pack.worker.ts', import.meta.url), { type: 'module' })));
    for (const w of this.workers) w.onmessage = ({ data }: MessageEvent<Done>) => this.receive(data);
    this.eye = eyes[0]!;
    const now: Promise<void>[] = [];
    const behind: { stack: Stack; level: number; near: number }[] = [];
    let done = 0;
    for (const stack of this.stacks) {
      const near = Math.min(...eyes.map((e) => away(stack, e)));
      const seen = near < 160 || inView(stack, view);
      stack.levels.forEach((_, i) => {
        const until = stack.levels[i + 1]?.distance;
        if (until === undefined ? stack.instances && near > SMALL : near > until + 25) return;
        if (seen) now.push(this.ask(stack, i).then(() => onProgress?.(++done, now.length)));
        else behind.push({ stack, level: i, near });
      });
    }
    let waiting = true;
    const drain = (): void => {
      this.take(Infinity);
      if (waiting) setTimeout(drain, 8);
    };
    drain();
    await Promise.all(now);
    waiting = false;
    this.take(Infinity);
    if (this.failed) throw new Error('fetch of a part of the city failed');
    this.late = 0;
    this.coarse = Promise.all(behind.sort((a, b) => a.near - b.near).map((b) => this.ask(b.stack, b.level)));
  };

  private ask(stack: Stack, level: number): Promise<void> {
    stack.asked[level] = true;
    const id = this.next++;
    return new Promise((done) => {
      this.jobs.set(id, { stack, level, done });
      const { anchor, lightmap, instances } = stack;
      this.workers[id % this.workers.length]!.postMessage({ id, url: `${this.base}/${stack.levels[level]!.file}`, anchor, lightmap, instances } satisfies Job);
    });
  }

  private receive(data: Done): void {
    const job = this.jobs.get(data.id)!;
    this.jobs.delete(data.id);
    if ('parts' in data) this.arrived.push({ stack: job.stack, level: job.level, parts: data.parts });
    else {
      // The coarser level stays. The next look asks again.
      this.failed = true;
      job.stack.asked[job.level] = false;
      this.onError(data.error);
    }
    job.done();
  }

  /** Hands arrived levels to the pools, up to a number of bytes. */
  private take(limit: number): void {
    let bytes = 0;
    while (this.arrived.length > 0 && bytes < limit) {
      const { stack, level, parts } = this.arrived.shift()!;
      if (parts.length === 0) continue;
      bytes += parts.reduce((n, p) => n + p.vertices.byteLength + p.indices.byteLength, 0);
      const first = this.world.append(parts);
      this.grown = true;
      stack.parts[level] = { first, count: parts.length };
      ranges(stack).forEach((r, i) => {
        const own = stack.parts[i];
        if (r && own) this.world.setRange(own.first, own.count, r[0], r[1]);
      });
      const until = stack.levels[level + 1]?.distance;
      if (until !== undefined && away(stack, this.eye) < until * 0.93) this.late++;
    }
  }

  /** Once per displayed frame. True about once a second while the city is growing, when shadows need drawing again. */
  update(eye: V3, dt: number): boolean {
    this.eye = eye;
    this.take(PER_FRAME);
    this.settled += dt;
    const grown = this.grown && this.settled > 1;
    if (grown) {
      this.grown = false;
      this.settled = 0;
    }
    this.clock -= dt;
    if (this.clock <= 0) {
      this.clock = 0.4;
      const list: { stack: Stack; level: number; urgency: number }[] = [];
      for (const stack of this.stacks) {
        const d = away(stack, eye);
        stack.levels.forEach((_, i) => {
          if (stack.asked[i]) return;
          const until = stack.levels[i + 1]?.distance ?? Infinity;
          if (d < until + AHEAD) list.push({ stack, level: i, urgency: until === Infinity ? 400 + d : d - until });
        });
      }
      this.wanted = list.sort((a, b) => a.urgency - b.urgency);
    }
    while (this.jobs.size < FLYING && this.wanted.length > 0) {
      const { stack, level } = this.wanted.shift()!;
      if (!stack.asked[level]) void this.ask(stack, level);
    }
    return grown;
  }

  state(): Record<string, number> {
    const levels = this.stacks.flatMap((s) => s.parts);
    return { levels: levels.length, here: levels.filter(Boolean).length, flying: this.jobs.size, late: this.late, gpuMB: Math.round(this.world.bytes / 1048576), trianglesM: Math.round(this.world.triangles / 1e4) / 100 };
  }

  dispose(): void {
    for (const w of this.workers) w.terminate();
  }
}
