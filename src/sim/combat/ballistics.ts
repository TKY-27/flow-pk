import type { Rng } from '../../core/rng';
import type { CollisionWorld } from '../collision';
import type { BodyPart } from '../pursuit/contract';
import { surfaceProps, type SurfaceClass } from '../surfaces';
import { clamp, dot, len, mad, mul, norm, sub, v3, yawDir, yawRight, type V3 } from '../vec';

/** How a surface takes a 9 mm round. `depth`: metres it goes through with full energy. `graze`: sine of the steepest angle that still bounces. */
const STOPPING: Readonly<Record<SurfaceClass, { depth: number; graze: number }>> = {
  plaster: { depth: 0.09, graze: 0.12 },
  concrete: { depth: 0.012, graze: 0.3 },
  gravel: { depth: 0.02, graze: 0.12 },
  membrane: { depth: 0.03, graze: 0.12 },
  bitumen: { depth: 0.03, graze: 0.12 },
  asphalt: { depth: 0.015, graze: 0.24 },
  stone: { depth: 0.01, graze: 0.32 },
  tile: { depth: 0.02, graze: 0.3 },
  sheet_metal: { depth: 0.006, graze: 0.3 },
  steel: { depth: 0.003, graze: 0.42 },
  wood: { depth: 0.16, graze: 0.1 },
  carpet: { depth: 0.05, graze: 0 },
  rubber: { depth: 0.05, graze: 0 },
  glass: { depth: 0.03, graze: 0.18 },
  fabric: { depth: 0.5, graze: 0 },
  plastic: { depth: 0.04, graze: 0.1 },
  soil: { depth: 0.12, graze: 0.08 },
  brick: { depth: 0.03, graze: 0.2 },
  foliage: { depth: 1, graze: 0 },
};
/** Thin skins that are hollow behind are shot through whatever lies in the plan. */
const SKIN: Partial<Record<SurfaceClass, true>> = { glass: true, sheet_metal: true, plastic: true };

/** A person as a round sees one. */
export interface Target {
  id: number | 'runner';
  capsules: { a: V3; b: V3; r: number; part: BodyPart }[];
}

/** Capsules of a person from posture alone, precise enough to tell a leg from a chest. */
export function silhouette(com: V3, yaw: number, stature: number, low: boolean, feet?: readonly [V3, V3]): Target['capsules'] {
  const f = yawDir(yaw);
  const r = yawRight(yaw);
  const up = (p: V3, y: number): V3 => ({ ...p, y: p.y + y });
  if (low) {
    const head = mad(com, f, -0.55);
    return [
      { a: up(head, 0.14), b: up(head, 0.14), r: 0.12, part: 'head' },
      { a: mad(com, f, -0.35), b: mad(com, f, -0.1), r: 0.18, part: 'chest' },
      { a: com, b: mad(com, f, 0.15), r: 0.16, part: 'belly' },
      { a: mad(mad(com, f, 0.2), r, -0.1), b: mad(mad(com, f, 0.95), r, -0.12), r: 0.09, part: 'leftLeg' },
      { a: mad(mad(com, f, 0.2), r, 0.1), b: mad(mad(com, f, 0.95), r, 0.12), r: 0.09, part: 'rightLeg' },
    ];
  }
  const hip = up(com, -0.06);
  const leg = (s: -1 | 1, foot: V3 | undefined): Target['capsules'][number] => ({
    a: mad(hip, r, s * 0.11),
    b: foot && len(sub(foot, com)) < 1.3 ? up(foot, 0.08) : up(mad(com, r, s * 0.12), -0.86 * stature),
    r: 0.085,
    part: s < 0 ? 'leftLeg' : 'rightLeg',
  });
  const lean = mad(up(com, 0.68 * stature), f, 0.05);
  return [
    { a: lean, b: lean, r: 0.115, part: 'head' },
    { a: up(com, 0.2), b: up(com, 0.42 * stature + 0.02), r: 0.17, part: 'chest' },
    { a: up(com, -0.06), b: up(com, 0.12), r: 0.155, part: 'belly' },
    { a: mad(up(com, 0.4 * stature), r, -0.24), b: mad(mad(up(com, 0.02), r, -0.3), f, 0.12), r: 0.055, part: 'leftArm' },
    { a: mad(up(com, 0.4 * stature), r, 0.24), b: mad(mad(up(com, 0.02), r, 0.3), f, 0.12), r: 0.055, part: 'rightArm' },
    leg(-1, feet?.[0]),
    leg(1, feet?.[1]),
  ];
}

/** First contact of a ray with a capsule, or Infinity. Marches by distance, which is exact enough at this size. */
function rayCapsule(o: V3, d: V3, max: number, a: V3, b: V3, r: number): number {
  // Closest approach between the ray and the segment.
  const ab = sub(b, a);
  const ao = sub(o, a);
  const e = dot(ab, ab);
  const f = dot(d, ab);
  const c = dot(d, ao);
  const g = dot(ab, ao);
  const m = e - f * f;
  let t = m > 1e-9 ? (f * g - c * e) / m : -c;
  let s = e > 1e-9 ? clamp((g + f * t) / e, 0, 1) : 0;
  t = dot(sub(mad(a, ab, s), o), d);
  s = e > 1e-9 ? clamp((g + f * t) / e, 0, 1) : 0;
  const near = sub(mad(o, d, t), mad(a, ab, s));
  const off = dot(near, near);
  if (off > r * r) return Infinity;
  const enter = t - Math.sqrt(r * r - off);
  return enter > -0.05 && enter < max ? Math.max(0, enter) : Infinity;
}

export interface Strike {
  id: number | 'runner';
  part: BodyPart;
  at: V3;
  dir: V3;
  energy: number;
}
export interface Mark {
  kind: 'stop' | 'ricochet' | 'enter' | 'exit';
  at: V3;
  normal: V3;
  surface: number;
  energy: number;
}
export interface Flight {
  /** Muzzle, every bounce or exit, and the end. */
  path: V3[];
  strikes: Strike[];
  marks: Mark[];
}

/** Follows a round until it stops. Same world, same round, same result. */
export function shoot(world: CollisionWorld, targets: readonly Target[], muzzle: V3, dir: V3, rng: Rng, range = 160): Flight {
  const out: Flight = { path: [{ ...muzzle }], strikes: [], marks: [] };
  let o = muzzle;
  let d = norm(dir);
  let energy = 1;
  let left = range;
  for (let leg = 0; leg < 5 && energy > 0.12 && left > 0; leg++) {
    const wall = world.raycast(o, d, left);
    const max = wall ? wall.dist : left;
    const here: Strike[] = [];
    for (const t of targets) {
      if (out.strikes.some((s) => s.id === t.id)) continue;
      let best = Infinity;
      let part: BodyPart = 'chest';
      for (const c of t.capsules) {
        const at = rayCapsule(o, d, max, c.a, c.b, c.r);
        if (at < best) {
          best = at;
          part = c.part;
        }
      }
      if (best < Infinity) here.push({ id: t.id, part, at: mad(o, d, best), dir: d, energy });
    }
    here.sort((a, b) => dot(sub(a.at, o), d) - dot(sub(b.at, o), d));
    const body = here[0];
    if (body) {
      // Bodies stop a pistol round.
      out.strikes.push(body);
      out.path.push(body.at);
      return out;
    }
    if (!wall) {
      out.path.push(mad(o, d, left));
      return out;
    }
    out.path.push(wall.point);
    left -= wall.dist;
    const cls = surfaceProps(wall.surface).class;
    const s = STOPPING[cls];
    const into = -dot(d, wall.face);
    if (into < s.graze * (0.8 + 0.4 * rng.next())) {
      out.marks.push({ kind: 'ricochet', at: wall.point, normal: wall.face, surface: wall.surface, energy });
      const away = mad(d, wall.face, into * (1.25 + rng.next() * 0.5));
      const jitter = 0.05;
      d = norm(v3(away.x + rng.range(-jitter, jitter), away.y + rng.range(-jitter, jitter), away.z + rng.range(-jitter, jitter)));
      o = mad(wall.point, wall.face, 0.01);
      energy *= 0.55;
      continue;
    }
    // Look for the far side of whatever this is.
    const reach = s.depth * energy;
    const inside = mad(wall.point, d, 0.004);
    const back = world.raycast(inside, d, 0.6);
    const thick = SKIN[cls] ? 0 : back ? back.dist + 0.004 : Infinity;
    if (thick <= reach) {
      out.marks.push({ kind: 'enter', at: wall.point, normal: wall.face, surface: wall.surface, energy });
      energy *= SKIN[cls] ? 0.8 : 1 - 0.7 * (thick / s.depth);
      const exit = SKIN[cls] ? wall.point : (back as NonNullable<typeof back>).point;
      out.marks.push({ kind: 'exit', at: exit, normal: mul(wall.face, -1), surface: wall.surface, energy });
      const spread = 0.02 / Math.max(0.3, energy);
      d = norm(v3(d.x + rng.range(-spread, spread), d.y + rng.range(-spread, spread), d.z + rng.range(-spread, spread)));
      o = mad(exit, d, 0.01);
      continue;
    }
    out.marks.push({ kind: 'stop', at: wall.point, normal: wall.face, surface: wall.surface, energy });
    return out;
  }
  return out;
}

/** Closest distance between a flight path and a point, for rounds that pass a head. */
export function passes(path: readonly V3[], p: V3): { distance: number; at: V3 } {
  let distance = Infinity;
  let at = path[0] as V3;
  for (let i = 1; i < path.length; i++) {
    const a = path[i - 1] as V3;
    const ab = sub(path[i] as V3, a);
    const t = clamp(dot(sub(p, a), ab) / Math.max(1e-9, dot(ab, ab)), 0, 1);
    const q = mad(a, ab, t);
    const d = len(sub(p, q));
    if (d < distance) {
      distance = d;
      at = q;
    }
  }
  return { distance, at };
}
