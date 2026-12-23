import { assetUrl } from '../core/fetch';
import type { Packed, Triple, World, WorldFile } from '../render/world';
import { dist, type V3 } from '../sim/vec';
import type { Done, Job } from './pack.worker';

/** Metres before the distance at which a level is needed that it is asked for. At a sprint, 60 m are eight seconds. */
const AHEAD = 60;
/** A finer level goes when the runner is this much further away than where it was asked for. */
const BEHIND = 60;
/** Metres from which something behind the first view still throws a shadow into it. */
const SHADOW = 120;
/** Houses further off than this that the first view does not show follow while the run begins. */
const BACKDROP = 500;
/** Props further off than this are left out until the first view stands. */
const SMALL = 220;
const WORKERS = 3;
/** Requests under way at once, and bytes handed to the GPU per frame. */
const FLYING = 9;
const PER_FRAME = 5e6;

type Box = Pick<WorldFile['chunks'][number], 'min' | 'max'>;

/** A model of the world with the places it stands at: one box for a chunk, one per chunk its copies stand on for a prop. */
export interface Stack {
  model: number;
  prop: boolean;
  boxes: Box[];
  /** Where the renderer measures a chunk's distance from. Copies of a prop have one each, so their boxes have to do. */
  centre: V3 | null;
  /** Finest first. */
  levels: { file: string; distance: number }[];
  asked: boolean[];
}

/** In the order of `World.models`: chunks, then props. Props nobody placed have no boxes and are never loaded. */
export function stacksOf(file: Pick<WorldFile, 'chunks' | 'instances' | 'props'>): Stack[] {
  const groups = new Map<string, Map<string, Box>>();
  for (const { prop, chunk = '', pos } of file.instances ?? []) {
    let boxes = groups.get(prop);
    if (!boxes) groups.set(prop, (boxes = new Map()));
    const box = boxes.get(chunk);
    if (!box) boxes.set(chunk, { min: [...pos], max: [...pos] });
    else for (const k of [0, 1, 2] as const) [box.min[k], box.max[k]] = [Math.min(box.min[k], pos[k]), Math.max(box.max[k], pos[k])];
  }
  const make = (model: number, prop: boolean, boxes: Box[], levels: Stack['levels']): Stack => ({
    model, prop, boxes, centre: prop ? null : middle(boxes[0]!), levels, asked: levels.map(() => false),
  });
  return [
    ...file.chunks.map((c, i) => make(i, false, [c], c.lods)),
    ...Object.entries(file.props ?? {}).map(([name, p], i) => make(file.chunks.length + i, true, [...(groups.get(name)?.values() ?? [])], p.lods)),
  ];
}

const middle = ({ min, max }: Box): V3 => ({ x: (min[0] + max[0]) / 2, y: (min[1] + max[1]) / 2, z: (min[2] + max[2]) / 2 });

/** The distance by which the renderer chooses a level. */
export const reach = (s: Stack, p: V3): number => (s.centre ? dist(s.centre, p) : away(s.boxes, p));

/** Metres from a point to the nearest side of the nearest box. */
export function away(boxes: readonly Box[], p: V3): number {
  const d = (v: number, lo: number, hi: number): number => Math.max(lo - v, 0, v - hi);
  return boxes.reduce((least, s) => Math.min(least, Math.hypot(d(p.x, s.min[0], s.max[0]), d(p.y, s.min[1], s.max[1]), d(p.z, s.min[2], s.max[2]))), Infinity);
}

/** Whether anything in a box may stand in a picture of up to 118 degrees. Generous: the box counts as a ball. */
export function inView(s: Box, view: { pos: Triple; yaw: number }): boolean {
  const x = (s.min[0] + s.max[0]) / 2 - view.pos[0];
  const z = (s.min[2] + s.max[2]) / 2 - view.pos[2];
  const d = Math.hypot(x, z);
  const r = Math.hypot(s.max[0] - s.min[0], s.max[2] - s.min[2]) / 2;
  if (d < r + 1) return true;
  const off = Math.abs(Math.atan2(-x, -z) - view.yaw) % (2 * Math.PI);
  return Math.min(off, 2 * Math.PI - off) < 1.1 + Math.asin(r / d);
}

/**
 * Brings the city in as it is needed: the coarsest level of every chunk and all that is near the first view before play,
 * the rest ahead of the runner. A level always arrives while a coarser one covers its place, and normally long before
 * the distance at which the two change, so nothing appears in the picture. Finer levels of chunks left behind are given back.
 */
export class Streamer {
  private readonly workers: Worker[] = [];
  private readonly jobs = new Map<number, { stack: Stack; level: number; done: () => void }>();
  private readonly arrived: { stack: Stack; level: number; packed: Packed }[] = [];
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
  private lens = 1;
  /** Metres ahead of need. Nobody runs before the run can begin, so until `go` the line belongs to what the start waits for. */
  private ahead = 5;
  go(): void {
    this.ahead = AHEAD;
  }

  constructor(private readonly onError: (message: string) => void) {}

  /** Everything has its coarsest level, and what stands around the start the level that is due there. Play waits for it. */
  coarse: Promise<unknown> = Promise.resolve();

  /**
   * The first load, in the shape of the renderer's `MeshLoader`. It resolves with everything that `view`, the first picture, shows or takes a
   * shadow from. `eyes` are places to have complete around, which `coarse` waits for.
   */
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
      const near = Math.min(...eyes.map((e) => away(stack.boxes, e)));
      const due = Math.min(...eyes.map((e) => reach(stack, e)));
      const seen = near < 3 || stack.boxes.some((b) => inView(b, view));
      stack.levels.forEach((_, i) => {
        const until = stack.levels[i + 1]?.distance;
        if (until === undefined ? stack.prop && near > SMALL : due > until * 1.07 + 3) return;
        const must = seen || (until === undefined && near < SHADOW);
        // What stands behind the first view may be one level too coarse for the second it takes to turn round.
        if (!must && (until === undefined ? near > BACKDROP : due > until * 0.45)) return;
        if (must) now.push(this.ask(stack, i).then(() => onProgress?.(++done, now.length)));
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
      this.workers[id % this.workers.length]!.postMessage({ id, url: assetUrl(`${this.base}/${stack.levels[level]!.file}`), anchor: this.world.anchorOf(stack.model) } satisfies Job);
    });
  }

  private receive(data: Done): void {
    const job = this.jobs.get(data.id)!;
    this.jobs.delete(data.id);
    if ('packed' in data) this.arrived.push({ stack: job.stack, level: job.level, packed: data.packed });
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
      const { stack, level, packed } = this.arrived.shift()!;
      bytes += packed.vertices.byteLength + packed.indices.byteLength;
      this.world.put(stack.model, level, packed);
      this.grown = true;
      const until = stack.levels[level + 1]?.distance;
      if (until !== undefined && reach(stack, this.eye) * this.lens < until * 0.93) this.late++;
    }
  }

  /** Once per displayed frame, with the scale of distances the renderer uses for this lens. True about once a second while the city is growing, when shadows need drawing again. */
  update(eye: V3, dt: number, lens = 1): boolean {
    this.eye = eye;
    this.lens = lens;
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
        const d = reach(stack, eye) * lens;
        const { held } = this.world.models[stack.model]!;
        stack.levels.forEach((_, i) => {
          const until = stack.levels[i + 1]?.distance ?? Infinity;
          if (!stack.asked[i]) {
            if (d < until + this.ahead) list.push({ stack, level: i, urgency: until === Infinity ? 400 + d : d - until });
          } else if (held[i] && !stack.prop && d > until + AHEAD + BEHIND) {
            this.world.drop(stack.model, i);
            stack.asked[i] = false;
          }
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
    const levels = this.world.models.flatMap((m) => m.held);
    return { levels: levels.length, here: levels.filter(Boolean).length, flying: this.jobs.size, late: this.late, gpuMB: Math.round(this.world.bytes / 1048576), trianglesM: Math.round(this.world.triangles / 1e4) / 100 };
  }

  dispose(): void {
    for (const w of this.workers) w.terminate();
  }
}
