import type { Hit } from '../sim/collision';
import { surfaceProps, type SurfaceClass } from '../sim/surfaces';
import type { V3 } from '../sim/vec';

/** The only thing audio needs from the world. `CollisionWorld` satisfies it as it is. */
export interface AcousticWorld {
  raycast(origin: V3, direction: V3, max: number): Pick<Hit, 'dist' | 'point' | 'normal' | 'surface'> | null;
}

export const SPACES = ['roof', 'street', 'lane', 'stair', 'corridor', 'room', 'hall', 'carpark'] as const;
export type Space = (typeof SPACES)[number];
const INDOOR: Record<Space, number> = { roof: 0, street: 0, lane: 0, stair: 1, corridor: 1, room: 1, hall: 1, carpark: 0.75 };

/** Mid-frequency reflection factor of each surface class. */
const REFLECT: Record<SurfaceClass, number> = {
  plaster: 0.95, concrete: 0.97, gravel: 0.6, membrane: 0.85, bitumen: 0.85, asphalt: 0.93, stone: 0.97, tile: 0.98, sheet_metal: 0.94, steel: 0.94,
  wood: 0.88, carpet: 0.65, rubber: 0.85, glass: 0.95, fabric: 0.5, plastic: 0.85, soil: 0.5, brick: 0.94, foliage: 0.4,
};

const REACH = 90;
const COUNT = 64;
export const SPEED_OF_SOUND = 343;

/**
 * Sixteen level directions measure width and length, which slanted rays cannot do under a low ceiling. The other 48 are
 * evenly spread over the sphere (Fibonacci). The two kinds alternate so that every few rays cover both.
 */
const LEVEL = 16;
const DIRECTIONS: V3[] = Array.from({ length: COUNT }, (_, i) => {
  if (i % 4 === 0) {
    const a = (((i / 4) * 5) % LEVEL) * ((2 * Math.PI) / LEVEL);
    return { x: Math.cos(a), y: 0, z: Math.sin(a) };
  }
  const n = COUNT - LEVEL;
  const k = ((i - 1 - Math.floor(i / 4)) * 23) % n;
  const y = 1 - (2 * (k + 0.5)) / n;
  const r = Math.sqrt(1 - y * y);
  const a = k * Math.PI * (3 - Math.sqrt(5));
  return { x: r * Math.cos(a), y, z: r * Math.sin(a) };
});

/** Which direction is a mirror for one's own sounds, and how far. */
export interface Reflector {
  distance: number;
  direction: V3;
  strength: number;
}

/** `cover` is the share of upward rays that end on something overhead rather than on a wall or in the sky. */
const FEATURES: Record<Space, { cover: number; width: number; length: number; ceiling: number }> = {
  roof: { cover: 0, width: 75, length: 90, ceiling: REACH },
  street: { cover: 0, width: 18, length: 80, ceiling: REACH },
  lane: { cover: 0, width: 3.8, length: 50, ceiling: REACH },
  stair: { cover: 1, width: 2.9, length: 5.6, ceiling: 4 },
  corridor: { cover: 1, width: 2.1, length: 32, ceiling: 2.6 },
  room: { cover: 1, width: 7, length: 11, ceiling: 2.8 },
  hall: { cover: 1, width: 26, length: 44, ceiling: 13 },
  carpark: { cover: 1, width: 32, length: 60, ceiling: 2.7 },
};

/**
 * What kind of space the listener is in, sensed from ray queries and changing continuously.
 * A few rays per frame refresh one sphere of 64, so the cost is flat and the answer is at most a tenth of a second old.
 */
export class Surroundings {
  /** Share of each space, summing to 1. */
  readonly weights = new Float32Array(SPACES.length).fill(0);
  /** 0 outdoors, 1 indoors. */
  indoors = 0;
  /** Share of the upper hemisphere that is open sky. */
  sky = 1;
  /** Level correction in dB for rooms harder or softer than the ones the responses were traced in. */
  liveness = 0;
  reflectors: Reflector[] = [];
  private readonly distance = new Float32Array(COUNT).fill(REACH);
  private readonly reflect = new Float32Array(COUNT).fill(0);
  private readonly facing = new Float32Array(COUNT).fill(0);
  private readonly hit = new Uint8Array(COUNT);
  /** Ray ended on a surface that faces down. */
  private readonly overhead = new Uint8Array(COUNT);
  private cursor = 0;
  /** 1 when something is straight overhead. In a stairwell almost no other ray finds the ceiling. */
  private above = 0;

  constructor() {
    this.weights[0] = 1;
  }

  /** `seconds` is the time constant of the change; 0 jumps. */
  sense(world: AcousticWorld, ear: V3, dt: number, rays = 12, seconds = 0.22): void {
    for (let n = 0; n < rays; n++) {
      const i = this.cursor;
      this.cursor = (i + 1) % COUNT;
      const d = DIRECTIONS[i]!;
      const h = world.raycast(ear, d, REACH);
      this.hit[i] = h ? 1 : 0;
      this.overhead[i] = h && h.normal.y < -0.5 ? 1 : 0;
      this.distance[i] = h ? h.dist : REACH;
      this.reflect[i] = h ? REFLECT[surfaceProps(h.surface).class] : 0;
      this.facing[i] = h ? Math.abs(h.normal.x * d.x + h.normal.y * d.y + h.normal.z * d.z) : 0;
    }
    this.above = world.raycast(ear, { x: 0, y: 1, z: 0 }, REACH) ? 1 : 0;
    this.classify(seconds <= 0 ? 1 : 1 - Math.exp(-dt / seconds));
  }

  /** Distance to the nearest obstacle roughly along a horizontal heading. */
  clearance(x: number, z: number): number {
    let best = REACH;
    for (let i = 0; i < COUNT; i++) {
      const d = DIRECTIONS[i]!;
      if (d.x * x + d.z * z > 0.72) best = Math.min(best, this.distance[i]!);
    }
    return best;
  }

  private classify(blend: number): void {
    // Opposite distances along eight level axes give width and length; upward rays give sky and ceiling.
    const reach = new Float32Array(LEVEL).fill(REACH);
    let open = 0;
    let upward = 0;
    let ceiling = 0;
    let roofed = 0;
    let covered = 0;
    let steep = 0;
    let bounce = 0;
    let hits = 0;
    const mirrors: Reflector[] = [];
    for (let i = 0; i < COUNT; i++) {
      const d = DIRECTIONS[i]!;
      const dist = this.distance[i]!;
      if (this.hit[i]) {
        bounce += this.reflect[i]!;
        hits++;
      }
      if (d.y > 0.25) {
        upward += d.y;
        if (!this.hit[i]) open += d.y;
        // The closer to vertical, the more a ray says about the ceiling and the less about the walls.
        const weight = d.y ** 4;
        steep += weight;
        if (this.overhead[i]) {
          covered += weight;
          ceiling += Math.log(Math.max(0.3, dist * d.y));
          roofed++;
        }
      }
      if (i % 4 === 0) reach[((i / 4) * 5) % LEVEL] = dist;
      // A mirror must face us and not be the ground we stand on.
      if (this.hit[i] && this.facing[i]! > 0.8 && d.y > -0.4 && dist > 0.6 && dist < 40) {
        mirrors.push({ distance: dist * this.facing[i]!, direction: d, strength: this.reflect[i]! * this.facing[i]! ** 3 });
      }
    }
    this.sky += blend * (open / upward - this.sky);
    let width = Infinity;
    let length = 0;
    for (let s = 0; s < LEVEL / 2; s++) {
      const span = reach[s]! + reach[s + LEVEL / 2]!;
      width = Math.min(width, span);
      length = Math.max(length, span);
    }
    const height = roofed ? Math.exp(ceiling / roofed) : REACH;
    const cover = 0.35 * (covered / steep) + 0.65 * this.above;

    let total = 0;
    const next = SPACES.map((space) => {
      const f = FEATURES[space];
      const e =
        ((cover - f.cover) / 0.27) ** 2 +
        (Math.log(width / f.width) / 0.62) ** 2 +
        (Math.log(length / f.length) / 1.0) ** 2 +
        cover * f.cover * (Math.log((height + 1.5) / (f.ceiling + 1.5)) / 0.6) ** 2;
      const w = Math.exp(-0.5 * e) + 1e-9;
      total += w;
      return w;
    });
    this.indoors = 0;
    for (let i = 0; i < SPACES.length; i++) {
      this.weights[i]! += blend * (next[i]! / total - this.weights[i]!);
      this.indoors += this.weights[i]! * INDOOR[SPACES[i]!];
    }
    const average = hits ? bounce / hits : 0.9;
    this.liveness += blend * (Math.max(-6, Math.min(3, 10 * Math.log10((1 - 0.9) / Math.max(0.02, 1 - average)))) - this.liveness);

    // Keep the nearest mirror in each of a few directions.
    mirrors.sort((a, b) => a.distance - b.distance);
    this.reflectors = [];
    for (const m of mirrors) {
      if (this.reflectors.every((k) => k.direction.x * m.direction.x + k.direction.y * m.direction.y + k.direction.z * m.direction.z < 0.7)) this.reflectors.push(m);
      if (this.reflectors.length === 6) break;
    }
  }
}

export interface Path {
  /** Extra loss relative to a clear line, dB, at most 0. */
  gainDb: number;
  /** Low-pass corner that stands for the frequency dependence of the detour, Hz. */
  cutoff: number;
  /** Where the sound seems to come from: the source, or the edge it bends around, pushed out to the full path length. */
  from: V3;
  distance: number;
}

/**
 * Line of sight, or the shortest way around. Detours over the top and past both sides are tried at three sizes.
 * Loss follows Maekawa's screen formula with N = 2δf/c; with no way around, the wall itself is heard.
 */
export function trace(world: AcousticWorld | null, source: V3, ear: V3): Path {
  const d = { x: source.x - ear.x, y: source.y - ear.y, z: source.z - ear.z };
  const distance = Math.max(0.05, Math.hypot(d.x, d.y, d.z));
  const clear: Path = { gainDb: 0, cutoff: 20000, from: source, distance };
  if (!world || distance < 0.7) return clear;
  const u = { x: d.x / distance, y: d.y / distance, z: d.z / distance };
  const first = world.raycast(ear, u, distance - 0.3);
  if (!first) return clear;

  const flat = Math.hypot(u.x, u.z) || 1;
  const side = { x: -u.z / flat, z: u.x / flat };
  let best: { p: V3; length: number } | null = null;
  for (const size of [1.2, 3.5, 9]) {
    for (const [ox, oy, oz] of [[0, size, 0], [side.x * size, 0, side.z * size], [-side.x * size, 0, -side.z * size]] as const) {
      // Just behind the face that blocks, so that a way round has to clear its edge.
      const p = { x: first.point.x + u.x * 0.2 + ox, y: first.point.y + u.y * 0.2 + oy, z: first.point.z + u.z * 0.2 + oz };
      const a = Math.hypot(p.x - ear.x, p.y - ear.y, p.z - ear.z);
      const b = Math.hypot(source.x - p.x, source.y - p.y, source.z - p.z);
      if ((best && a + b >= best.length) || a < 0.05 || b < 0.05) continue;
      if (world.raycast(ear, { x: (p.x - ear.x) / a, y: (p.y - ear.y) / a, z: (p.z - ear.z) / a }, a - 0.02)) continue;
      if (world.raycast(p, { x: (source.x - p.x) / b, y: (source.y - p.y) / b, z: (source.z - p.z) / b }, b - 0.3)) continue;
      best = { p, length: a + b };
    }
    if (best) break;
  }
  if (!best) return { gainDb: -32, cutoff: 260, from: source, distance };
  const detour = best.length - distance;
  const fresnel = (2 * detour * 500) / SPEED_OF_SOUND;
  const a = Math.hypot(best.p.x - ear.x, best.p.y - ear.y, best.p.z - ear.z);
  const k = best.length / a;
  return {
    gainDb: -Math.min(24, 10 * Math.log10(1 + 6.7 * fresnel)),
    cutoff: Math.max(420, Math.min(16000, 1500 / Math.sqrt(Math.max(detour, 0.01)))),
    from: { x: ear.x + (best.p.x - ear.x) * k, y: ear.y + (best.p.y - ear.y) * k, z: ear.z + (best.p.z - ear.z) * k },
    distance: best.length,
  };
}

/** Frequency at which dry coastal air has taken 3 dB over `metres`. */
export const airCutoff = (metres: number): number => Math.min(20000, 8000 * Math.pow(30 / Math.max(1, metres), 0.588));

/** Facades that will answer a loud noise: each gives a delay behind the direct sound, a level and a place. */
export function echoes(world: AcousticWorld, source: V3, ear: V3, around: Surroundings, limit = 4): { delay: number; gain: number; strength: number; from: V3; distance: number }[] {
  const direct = Math.max(1, Math.hypot(source.x - ear.x, source.y - ear.y, source.z - ear.z));
  const out: ReturnType<typeof echoes> = [];
  for (const m of around.reflectors) {
    // The nearest reflectors are heard through the early-reflection taps; these are the ones across the street.
    const reach = m.distance / Math.max(0.3, Math.hypot(m.direction.x, m.direction.z));
    const wall = { x: ear.x + m.direction.x * reach * 0.98, y: ear.y + 1.5, z: ear.z + m.direction.z * reach * 0.98 };
    const a = Math.hypot(source.x - wall.x, source.y - wall.y, source.z - wall.z);
    if (a < 1 || world.raycast(wall, { x: (source.x - wall.x) / a, y: (source.y - wall.y) / a, z: (source.z - wall.z) / a }, a - 0.4)) continue;
    const length = a + reach;
    if (length - direct < 4) continue;
    out.push({ delay: (length - direct) / SPEED_OF_SOUND, gain: (m.strength * direct) / length, strength: m.strength, from: wall, distance: length });
    if (out.length === limit) break;
  }
  return out;
}
