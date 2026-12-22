import type { V3 } from '../sim/vec';
import type { RouteSample } from './contract';

interface RoofData {
  /** Outline as x, z pairs. */
  p: number[];
  y: number;
  lo?: number;
  holes?: number[][];
}
interface MapData {
  version: number;
  roofs: RoofData[];
  ground: [number, number][];
}
export interface Roof {
  /** Highest walkable level. */
  y: number;
  outline: Path2D;
  rings: number[][];
  x0: number; x1: number; z0: number; z1: number;
}

const inRing = (p: number[], x: number, z: number): boolean => {
  let inside = false;
  for (let i = 0, j = p.length - 2; i < p.length; j = i, i += 2) {
    const zi = p[i + 1] as number, zj = p[j + 1] as number, xi = p[i] as number;
    if (zi > z !== zj > z && x < (((p[j] as number) - xi) * (z - zi)) / (zj - zi) + xi) inside = !inside;
  }
  return inside;
};

/** The roofs of the whole district, from tools/ui/map.py. */
export class RoofMap {
  readonly roofs: Roof[];
  private readonly ground: [number, number][];

  constructor(data: MapData) {
    if (data.version !== 1) throw new Error(`Unknown roof map version ${data.version}`);
    this.ground = data.ground.toSorted((a, b) => a[0] - b[0]);
    this.roofs = data.roofs.map((r) => {
      const rings = [r.p, ...(r.holes ?? [])];
      const outline = new Path2D();
      for (const ring of rings) {
        for (let i = 0; i < ring.length; i += 2) outline[i ? 'lineTo' : 'moveTo'](ring[i] as number, ring[i + 1] as number);
        outline.closePath();
      }
      const xs = r.p.filter((_, i) => i % 2 === 0), zs = r.p.filter((_, i) => i % 2 === 1);
      return { y: r.y, outline, rings, x0: Math.min(...xs), x1: Math.max(...xs), z0: Math.min(...zs), z1: Math.max(...zs) };
    });
  }

  static async load(): Promise<RoofMap> {
    const response = await fetch('/assets/ui/map.json');
    if (!response.ok) throw new Error(`Roof map: ${response.status}`);
    return new RoofMap((await response.json()) as MapData);
  }

  street(z: number): number {
    const g = this.ground;
    const last = g[g.length - 1] as [number, number];
    if (z > last[0]) return 0;
    let prev = g[0] as [number, number];
    for (const p of g) {
      if (z <= p[0]) return p[0] === prev[0] ? p[1] : prev[1] + ((p[1] - prev[1]) * (z - prev[0])) / (p[0] - prev[0]);
      prev = p;
    }
    return prev[1];
  }

  /** Highest level at a point that is not above `ceiling`, or the street. */
  level(x: number, z: number, ceiling: number): number {
    let y = this.street(z);
    for (const r of this.roofs) {
      if (r.y > y && r.y <= ceiling && x >= r.x0 && x <= r.x1 && z >= r.z0 && z <= r.z1 && inRing(r.rings[0] as number[], x, z) && !r.rings.slice(1).some((h) => inRing(h, x, z))) y = r.y;
    }
    return y;
  }
}

export interface Section {
  /** Metres along the route and level of the city there, one pair per metre. */
  profile: Float32Array;
  length: number;
  /** Distance along the route at a time of the run. */
  at(t: number): { d: number; y: number };
}

/** Cuts the city along a route: roofs under the feet, lanes between them. */
export function section(map: RoofMap, route: readonly RouteSample[]): Section {
  const cum = [0];
  for (let i = 1; i < route.length; i++) {
    const a = (route[i - 1] as RouteSample).pos, b = (route[i] as RouteSample).pos;
    cum.push((cum[i - 1] as number) + Math.hypot(b.x - a.x, b.z - a.z));
  }
  const length = cum[cum.length - 1] ?? 0;
  const lerp = (i: number, k: number): V3 => {
    const a = (route[i] as RouteSample).pos, b = (route[i + 1] ?? route[i] as RouteSample).pos;
    return { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k, z: a.z + (b.z - a.z) * k };
  };
  const profile = new Float32Array(Math.floor(length) + 1);
  for (let d = 0, i = 0; d < profile.length; d++) {
    while (i < cum.length - 2 && (cum[i + 1] as number) < d) i++;
    const span = (cum[i + 1] ?? 0) - (cum[i] as number);
    const p = lerp(i, span > 0 ? (d - (cum[i] as number)) / span : 0);
    // The runner may be mid-air above a lower roof, or on stairs inside a level the plan rounds off.
    profile[d] = map.level(p.x, p.z, Math.max((route[i] as RouteSample).pos.y, (route[i + 1] ?? (route[i] as RouteSample)).pos.y) + 0.6);
  }
  return {
    profile,
    length,
    at(t) {
      let i = 0;
      while (i < route.length - 2 && (route[i + 1] as RouteSample).t < t) i++;
      const a = route[i] as RouteSample, b = route[i + 1] ?? a;
      const k = b.t > a.t ? Math.min(1, Math.max(0, (t - a.t) / (b.t - a.t))) : 0;
      return { d: (cum[i] as number) + ((cum[i + 1] ?? (cum[i] as number)) - (cum[i] as number)) * k, y: a.pos.y + (b.pos.y - a.pos.y) * k };
    },
  };
}

/** The levels a roof can lie on, relative to the soles, metres. The upper bound is what a wall climb reaches. */
export type Tone = 'wall' | 'climb' | 'level' | 'drop' | 'deep';
export const tone = (dy: number): Tone => (dy > 3.4 ? 'wall' : dy > 1.2 ? 'climb' : dy > -1.6 ? 'level' : dy > -5.5 ? 'drop' : 'deep');

const wrap = (a: number): number => Math.atan2(Math.sin(a), Math.cos(a));
/** Angle from the view to a point, radians, positive to the left as `yaw` is. */
export const bearing = (from: V3, yaw: number, to: V3): number => wrap(Math.atan2(from.x - to.x, from.z - to.z) - yaw);

/** Where the marker goes when its site is out of view: a side, and how far down the side. */
export function edge(rel: number, last: -1 | 1): { side: -1 | 1; down: number } {
  // Straight behind, the side it came from wins, so the marker does not flicker across the screen.
  const side = Math.abs(rel) > 2.9 ? last : rel > 0 ? -1 : 1;
  return { side, down: Math.min(1, Math.max(0, (Math.abs(rel) - 0.7) / (Math.PI - 0.7))) };
}
