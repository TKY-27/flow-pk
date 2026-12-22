import * as M from '../../core/exact';
import type { Rng } from '../../core/rng';
import type { CollisionWorld, TriMesh } from '../collision';
import { DT } from '../contract';
import type { NavMap } from '../nav/graph';
import type { BirdsSnapshot, FoamSnapshot, HuntEvent, ItemSnapshot, LooseSnapshot, PaneSnapshot } from '../pursuit/contract';
import type { Noise, Veil } from '../pursuit/senses';
import { G } from '../tuning';
import { clamp01, dist, distH, dot, len, lenH, lerp, mad, mul, norm, sub, v3, type V3 } from '../vec';

/** A person near things: the runner or a unit. */
export interface Mover {
  com: V3;
  velocity: V3;
  runner: boolean;
}

/** Material ids of pipeline/materials.toml. */
const GLASS = 28;
const PLASTIC = 31;
const FOAM_FULL = 1.35;
const SWELL = 1.7;
const SET = 24;
const CRUMBLE = 2.6;

interface Foam extends FoamSnapshot {
  velocity: V3;
  built: number;
}
interface Loose extends LooseSnapshot {
  radius: number;
}
/** A line of washing. The city draws it; here it hides people and rustles when somebody runs through. */
interface Sheet {
  id: number;
  a: V3;
  b: V3;
  drop: number;
  /** When somebody last ran through it. */
  touched: number;
}
/** Metres of the squares by which washing is found. No line is longer. */
const SQUARE = 24;

export interface Layout {
  lines?: readonly { a: V3; b: V3 }[];
  panes?: readonly { centre: V3; normal: V3; half: readonly [number, number] }[];
}

/** Small things that notice people: glass, foam, pots, washing, birds, dropped guns. */
export class Things {
  readonly foam: Foam[] = [];
  readonly items: ItemSnapshot[] = [];
  readonly loose: Loose[] = [];
  private readonly sheets = new Map<string, Sheet[]>();
  readonly birds: BirdsSnapshot[] = [];
  readonly panes: PaneSnapshot[] = [];
  private id = 1;
  private t = 0;
  /** Cells that a pane or a lump of foam keeps closed, by its id. */
  private readonly closed = new Map<number, number[]>();

  constructor(
    private readonly world: CollisionWorld,
    private readonly map: NavMap,
    rng: Rng,
    layout: Layout,
  ) {
    for (const { a, b } of layout.lines ?? []) {
      const sheet = { id: this.id++, a: { ...a, y: a.y - 0.03 }, b: { ...b, y: b.y - 0.03 }, drop: rng.range(1.3, 1.7), touched: -1e9 };
      const key = `${Math.floor((a.x + b.x) / 2 / SQUARE)} ${Math.floor((a.z + b.z) / 2 / SQUARE)}`;
      this.sheets.set(key, [...(this.sheets.get(key) ?? []), sheet]);
    }
    for (const { centre, normal, half } of layout.panes ?? []) {
      const pane: PaneSnapshot = { id: this.id++, centre: { ...centre }, normal: { ...normal }, half: [half[0], half[1]], state: 'whole' };
      this.panes.push(pane);
      world.addChunk(`pane:${pane.id}`, quad(pane));
      const [u] = axes(pane);
      const foot = { ...centre, y: centre.y - half[1] };
      this.closed.set(pane.id, map.grid.close(mad(foot, u, -1), mad(foot, u, 1), 0.45));
    }
    // Pots by the walls, pigeons on the edges: where people left them and where pigeons sit.
    const { grid } = map;
    const kinds = ['can', 'pot', 'bucket', 'crate', 'chair'] as const;
    const wanted = Math.min(260, Math.round(grid.count / 2600));
    for (let tries = 0; tries < wanted * 30 && this.loose.length < wanted; tries++) {
      const c = rng.int(0, grid.count - 1);
      if (!grid.sky[c] || grid.room[c]! !== 1 || grid.y[c]! < grid.bounds.min.y + 5) continue;
      const kind = rng.pick(kinds);
      const radius = kind === 'can' ? 0.06 : kind === 'pot' || kind === 'bucket' ? 0.15 : 0.25;
      const p = grid.at(c);
      this.loose.push({ id: this.id++, kind, position: { x: p.x + rng.range(-0.2, 0.2), y: p.y + radius, z: p.z + rng.range(-0.2, 0.2) }, velocity: v3(), spin: 0, awake: false, radius });
    }
    for (let tries = 0; tries < 6000 && this.birds.length < wanted / 5; tries++) {
      const c = rng.int(0, grid.count - 1);
      if (!grid.sky[c] || grid.room[c]! !== 0 || grid.y[c]! < grid.bounds.min.y + 7) continue;
      const p = grid.at(c);
      if (this.birds.some((b) => distH(b.position, p) < 22)) continue;
      this.birds.push({ id: this.id++, position: p, count: rng.int(3, 9), flown: false });
    }
  }

  /** Washing whose middle may lie within half a square of the box between two points. */
  private *washing(p: V3, q: V3): Generator<Sheet> {
    const [low, high] = [-SQUARE / 2, SQUARE / 2];
    for (let i = Math.floor((Math.min(p.x, q.x) + low) / SQUARE); i <= Math.floor((Math.max(p.x, q.x) + high) / SQUARE); i++) {
      for (let k = Math.floor((Math.min(p.z, q.z) + low) / SQUARE); k <= Math.floor((Math.max(p.z, q.z) + high) / SQUARE); k++) yield* this.sheets.get(`${i} ${k}`) ?? [];
    }
  }

  /** Washing between two points. */
  readonly veil: Veil = (from, to) => {
    for (const s of this.washing(from, to)) {
      const mx = (s.a.x + s.b.x) / 2;
      const mz = (s.a.z + s.b.z) / 2;
      const reach = distH(s.a, s.b) / 2;
      // Skip lines that are not between the two.
      if (Math.min(from.x, to.x) > mx + reach || Math.max(from.x, to.x) < mx - reach || Math.min(from.z, to.z) > mz + reach || Math.max(from.z, to.z) < mz - reach) continue;
      const u = sub(s.b, s.a);
      const l = lenH(u);
      const n = v3(-u.z / l, 0, u.x / l);
      const p = dot(sub(from, s.a), n);
      const q = dot(sub(to, s.a), n);
      if (p * q >= 0) continue;
      const hit = mad(from, sub(to, from), p / (p - q));
      const along = dot(sub(hit, s.a), mul(u, 1 / (l * l)));
      if (along > 0.02 && along < 0.98 && hit.y < s.a.y && hit.y > s.a.y - s.drop) return true;
    }
    return false;
  };

  launchFoam(from: V3, to: V3, events: HuntEvent[], tick: number): void {
    const time = Math.max(0.35, distH(from, to) / 16);
    const velocity = v3((to.x - from.x) / time, (to.y - from.y) / time + (G * time) / 2, (to.z - from.z) / time);
    const f: Foam = { id: this.id++, phase: 'flight', position: { ...from }, radius: 0.09, full: FOAM_FULL, time: 0, velocity, built: 0 };
    this.foam.push(f);
    events.push({ type: 'foam', tick, foam: f.id, phase: 'flight', at: { ...from } });
  }

  drop(at: V3, rounds: number, yaw: number, events: HuntEvent[], tick: number): void {
    const ground = this.world.raycast({ ...at, y: at.y + 0.2 }, v3(0, -1, 0), 40);
    if (!ground) return;
    const item: ItemSnapshot = { id: this.id++, kind: 'handgun', rounds, position: { ...ground.point }, yaw };
    this.items.push(item);
    events.push({ type: 'item', tick, item: item.id, phase: 'drop', at: { ...ground.point } });
  }

  /** The gun within reach of a hand, if any. */
  itemNear(com: V3, reach: number): ItemSnapshot | null {
    return this.items.find((i) => i.rounds > 0 && distH(i.position, com) < reach && Math.abs(i.position.y - com.y) < 1.5) ?? null;
  }
  remove(item: ItemSnapshot): void {
    this.items.splice(this.items.indexOf(item), 1);
  }

  shotAt(path: readonly V3[], events: HuntEvent[], tick: number): void {
    for (const pane of this.panes) {
      if (pane.state === 'gone') continue;
      for (let i = 1; i < path.length; i++) {
        const at = crossing(pane, path[i - 1] as V3, path[i] as V3);
        if (!at) continue;
        if (pane.state === 'whole') {
          pane.state = 'cracked';
          events.push({ type: 'glass', tick, pane: pane.id, phase: 'crack', at, impulse: v3() });
        } else this.shatter(pane, at, mul(norm(sub(path[i] as V3, path[i - 1] as V3)), 3), events, tick);
      }
    }
    // Pigeons do not wait to see who it was.
    for (const b of this.birds) if (!b.flown && dist(b.position, path[0] as V3) < 45) this.flush(b, events, tick);
  }

  private shatter(pane: PaneSnapshot, at: V3, impulse: V3, events: HuntEvent[], tick: number): void {
    pane.state = 'gone';
    this.world.removeChunk(`pane:${pane.id}`);
    this.reopen(pane.id);
    events.push({ type: 'glass', tick, pane: pane.id, phase: 'break', at: { ...at }, impulse });
  }
  private reopen(id: number): void {
    this.map.grid.open(this.closed.get(id) ?? []);
    this.closed.delete(id);
  }
  /** Takes what this hunt put into the shared world and map out again. Call before a restart. */
  dispose(): void {
    for (const p of this.panes) if (p.state !== 'gone') this.world.removeChunk(`pane:${p.id}`);
    for (const f of this.foam) this.world.removeChunk(`foam:${f.id}`);
    for (const id of [...this.closed.keys()]) this.reopen(id);
  }
  private flush(b: BirdsSnapshot, events: HuntEvent[], tick: number): void {
    b.flown = true;
    events.push({ type: 'birds', tick, flock: b.id, at: { ...b.position } });
  }

  /** One tick. Returns noises that ears can pick up; the first mover is always the runner. */
  step(movers: readonly Mover[], tick: number, events: HuntEvent[], noises: Noise[], signs: V3[]): void {
    this.t += DT;
    const turn = tick % 4;
    for (const m of movers) this.touch(m, tick, turn, events, noises, signs);
    for (const o of this.loose) if (o.awake) this.roll(o, tick, events, noises);
    for (let i = this.foam.length - 1; i >= 0; i--) this.swell(this.foam[i] as Foam, movers, tick, events);
  }

  private touch(m: Mover, tick: number, turn: number, events: HuntEvent[], noises: Noise[], signs: V3[]): void {
    const speed = len(m.velocity);
    for (const pane of this.panes) {
      if (pane.state === 'gone') continue;
      const side = dot(sub(m.com, pane.centre), pane.normal);
      const into = -Math.sign(side) * dot(m.velocity, pane.normal);
      if (Math.abs(side) > 0.36 + into * DT || into < 2.6 || !crossing(pane, m.com, mad(m.com, m.velocity, 0.25))) continue;
      this.shatter(pane, m.com, mul(m.velocity, 0.6), events, tick);
      noises.push({ at: { ...m.com }, range: 55, tick, plain: true });
    }
    if (turn !== 0 || speed < 0.6) return;
    for (const b of this.birds) {
      if (b.flown || distH(b.position, m.com) > 3 + speed * 0.9 || Math.abs(b.position.y - m.com.y) > 6) continue;
      this.flush(b, events, tick);
      if (m.runner) signs.push({ ...b.position });
    }
    for (const s of this.washing(m.com, m.com)) {
      const mid = mul(v3(s.a.x + s.b.x, 0, s.a.z + s.b.z), 0.5);
      if (distH(mid, m.com) > 3.5 || m.com.y > s.a.y + 0.5 || m.com.y < s.a.y - 2.5) continue;
      const u = norm(sub(s.b, s.a));
      const n = v3(-u.z, 0, u.x);
      const off = dot(sub(m.com, s.a), n);
      if (Math.abs(off) > 0.35 || Math.abs(dot(sub(m.com, mid), u)) > distH(s.a, s.b) / 2) continue;
      if (tick - s.touched > 90) events.push({ type: 'sheet', tick, sheet: s.id, at: { ...m.com, y: s.a.y } });
      s.touched = tick;
    }
    for (const o of this.loose) {
      const d = distH(o.position, m.com);
      if (d > 0.3 + o.radius || m.com.y - o.position.y > 1.1 || m.com.y < o.position.y - 0.4) continue;
      const kick = o.kind === 'can' ? 1.1 : o.kind === 'crate' || o.kind === 'chair' ? 0.35 : 0.7;
      const away = norm(v3(o.position.x - m.com.x + m.velocity.x * 0.1, 0, o.position.z - m.com.z + m.velocity.z * 0.1));
      o.velocity = v3(away.x * speed * kick, 1 + speed * 0.18 * kick, away.z * speed * kick);
      o.spin = speed * 3;
      o.awake = true;
    }
  }

  private roll(o: Loose, tick: number, events: HuntEvent[], noises: Noise[]): void {
    o.velocity.y -= G * DT;
    const move = mul(o.velocity, DT);
    const hit = this.world.sweep(o.position, o.position, o.radius, move);
    if (!hit) {
      o.position = mad(o.position, move, 1);
      if (o.position.y < -20) o.awake = false;
      return;
    }
    o.position = mad(o.position, norm(move), Math.max(0, hit.dist - 0.001));
    const into = -dot(o.velocity, hit.normal);
    const slide = mad(o.velocity, hit.normal, into);
    const bounce = into > 0.8 ? into * 0.35 : 0;
    o.velocity = mad(mul(slide, into > 0.8 ? 0.8 : 1 - 2.2 * DT), hit.normal, bounce);
    o.spin *= 0.9;
    if (into > 1.2) {
      const range = into * (o.kind === 'can' || o.kind === 'bucket' ? 5 : 3.5);
      events.push({ type: 'loose', tick, loose: o.id, at: { ...hit.point }, speed: into, surface: hit.surface });
      noises.push({ at: { ...hit.point }, range, tick, plain: false });
    } else if (len(o.velocity) < 0.12) {
      o.awake = false;
      o.velocity = v3();
      o.spin = 0;
    }
  }

  private swell(f: Foam, movers: readonly Mover[], tick: number, events: HuntEvent[]): void {
    const say = (phase: Foam['phase'] | 'gone'): void => {
      events.push({ type: 'foam', tick, foam: f.id, phase, at: { ...f.position } });
    };
    const enter = (phase: Foam['phase']): void => {
      f.phase = phase;
      f.time = 0;
      say(phase);
    };
    if (f.phase === 'flight') {
      f.velocity.y -= G * DT;
      const move = mul(f.velocity, DT);
      const hit = this.world.sweep(f.position, f.position, f.radius, move);
      f.position = hit ? mad(f.position, norm(move), Math.max(0, hit.dist - 0.01)) : mad(f.position, move, 1);
      f.time = Math.min(1, f.time + DT);
      if (hit) enter('swell');
      else if (f.position.y < -20) this.foam.splice(this.foam.indexOf(f), 1);
      return;
    }
    if (f.phase === 'swell') {
      f.time += DT / SWELL;
      // It never closes over a person: it stops where somebody is.
      let room = f.full;
      for (const m of movers) room = Math.min(room, Math.max(0.15, dist(m.com, f.position) - 0.75));
      f.radius = Math.max(f.radius, Math.min(room, lerp(0.09, f.full, 1 - (1 - clamp01(f.time)) ** 2)));
      if (f.radius > f.built + 0.22 || f.time >= 1) {
        f.built = f.radius;
        this.world.addChunk(`foam:${f.id}`, blob(f.position, f.radius, f.id));
      }
      if (f.time >= 1) {
        this.closed.set(f.id, this.map.grid.close(f.position, f.position, f.radius + 0.25));
        enter('set');
      }
      return;
    }
    if (f.phase === 'set') {
      f.time += DT / SET;
      if (f.time >= 1) {
        this.world.removeChunk(`foam:${f.id}`);
        this.reopen(f.id);
        enter('crumble');
      }
      return;
    }
    f.time += DT / CRUMBLE;
    if (f.time < 1) return;
    say('gone');
    this.foam.splice(this.foam.indexOf(f), 1);
  }

  /** Solid foam near a place, for people who plan a way. */
  foamed(p: V3): boolean {
    return this.foam.some((f) => f.phase !== 'flight' && f.phase !== 'crumble' && dist(f.position, p) < f.full + 0.5);
  }
}

function axes(p: PaneSnapshot): [V3, V3] {
  const side = norm(v3(-p.normal.z, 0, p.normal.x), v3(1, 0, 0));
  return [mul(side, p.half[0]), v3(0, p.half[1], 0)];
}
function quad(p: PaneSnapshot): TriMesh {
  const [u, w] = axes(p);
  const c = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => mad(mad(p.centre, u, a as number), w, b as number));
  return { positions: c.flatMap((q) => [q.x, q.y, q.z]), indices: [0, 1, 2, 0, 2, 3], surfaces: [GLASS, GLASS] };
}
/** Where a segment goes through a pane. */
function crossing(p: PaneSnapshot, a: V3, b: V3): V3 | null {
  const d0 = dot(sub(a, p.centre), p.normal);
  const d1 = dot(sub(b, p.centre), p.normal);
  if (d0 * d1 >= 0) return null;
  const at = mad(a, sub(b, a), d0 / (d0 - d1));
  const [u, w] = axes(p);
  const off = sub(at, p.centre);
  return Math.abs(dot(off, u)) <= p.half[0] ** 2 && Math.abs(dot(off, w)) <= p.half[1] ** 2 ? at : null;
}

/** A lumpy dome, never the same twice. */
function blob(at: V3, r: number, seed: number): TriMesh {
  const positions: number[] = [];
  const indices: number[] = [];
  const rings = 5;
  const sides = 9;
  for (let i = 0; i <= rings; i++) {
    const a = (i / rings) * Math.PI;
    for (let k = 0; k < sides; k++) {
      const b = (k / sides) * 2 * Math.PI;
      const lump = 1 + 0.09 * M.sin(seed * 3.1 + i * 2.3 + k * 1.7);
      positions.push(at.x + r * lump * M.sin(a) * M.cos(b), at.y + r * lump * M.cos(a) * 0.85, at.z + r * lump * M.sin(a) * M.sin(b));
      if (i === rings) continue;
      const p = i * sides + k;
      const q = i * sides + ((k + 1) % sides);
      indices.push(p, q, p + sides, q, q + sides, p + sides);
    }
  }
  return { positions, indices, surfaces: new Array<number>(indices.length / 3).fill(PLASTIC) };
}
