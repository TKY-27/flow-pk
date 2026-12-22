import type { Limb, Verb } from './contract';
import { FORCE, G } from './tuning';
import { len, lerp, smooth, v3, type V3 } from './vec';

/**
 * Planned movement of the centre of mass between contacts. A path is a chain of segments that agree in position
 * and velocity where they meet. Without a contact a segment is a true ballistic arc, so gravity is never faked.
 */
export type Support = 'none' | 'leg' | 'legs' | 'arms' | 'mixed' | 'brace';

export interface Segment {
  time: number;
  support: Support;
  /** Polynomial coefficients c0..c5 per axis. */
  x: Poly;
  y: Poly;
  z: Poly;
}
type Poly = readonly [number, number, number, number, number, number];

export interface State {
  p: V3;
  v: V3;
}

const GRAVITY = v3(0, -G, 0);

export function ballistic(from: State, time: number): Segment {
  const { p, v } = from;
  return { time, support: 'none', x: [p.x, v.x, 0, 0, 0, 0], y: [p.y, v.y, -G / 2, 0, 0, 0], z: [p.z, v.z, 0, 0, 0, 0] };
}

/**
 * Moves from one state to another while in contact. The acceleration starts and ends at `a0` and `a1`, which
 * default to free fall, so forces grow from nothing and fade to nothing as they do when a foot or hand lands.
 */
export function push(support: Support, from: State, to: State, time: number, a0: V3 = GRAVITY, a1: V3 = GRAVITY): Segment {
  const axis = (p0: number, v0: number, q0: number, p1: number, v1: number, q1: number): Poly => {
    const T = time;
    const dp = p1 - p0 - v0 * T - 0.5 * q0 * T * T;
    const dv = v1 - v0 - q0 * T;
    const da = q1 - q0;
    return [
      p0,
      v0,
      q0 / 2,
      (10 * dp - 4 * dv * T + 0.5 * da * T * T) / T ** 3,
      (-15 * dp + 7 * dv * T - da * T * T) / T ** 4,
      (6 * dp - 3 * dv * T + 0.5 * da * T * T) / T ** 5,
    ];
  };
  return {
    time,
    support,
    x: axis(from.p.x, from.v.x, a0.x, to.p.x, to.v.x, a1.x),
    y: axis(from.p.y, from.v.y, a0.y, to.p.y, to.v.y, a1.y),
    z: axis(from.p.z, from.v.z, a0.z, to.p.z, to.v.z, a1.z),
  };
}

const pos = (c: Poly, t: number): number => c[0] + t * (c[1] + t * (c[2] + t * (c[3] + t * (c[4] + t * c[5]))));
const vel = (c: Poly, t: number): number => c[1] + t * (2 * c[2] + t * (3 * c[3] + t * (4 * c[4] + t * 5 * c[5])));
const acc = (c: Poly, t: number): number => 2 * c[2] + t * (6 * c[3] + t * (12 * c[4] + t * 20 * c[5]));

export const segState = (s: Segment, t: number): State => ({
  p: { x: pos(s.x, t), y: pos(s.y, t), z: pos(s.z, t) },
  v: { x: vel(s.x, t), y: vel(s.y, t), z: vel(s.z, t) },
});
export const segEnd = (s: Segment): State => segState(s, s.time);
/** Contact force per mass at time t. */
export const segForce = (s: Segment, t: number): V3 => ({ x: acc(s.x, t), y: acc(s.y, t) + G, z: acc(s.z, t) });

export function peakForce(s: Segment): number {
  let peak = 0;
  for (let i = 0; i <= 10; i++) peak = Math.max(peak, len(segForce(s, (s.time * i) / 10)));
  return peak;
}

const LIMIT: Record<Support, number> = { none: 0.01, ...FORCE };
export const withinStrength = (s: Segment, power: number): boolean =>
  s.support === 'none' || (peakForce(s) <= LIMIT[s.support] * power && !(s.support.startsWith('leg') && pulls(s)));

/** Feet push. A segment that would need them to pull the ground up is not a movement a body can make. */
function pulls(s: Segment): boolean {
  for (let i = 1; i < 10; i++) if (segForce(s, (s.time * i) / 10).y < -1.5) return true;
  return false;
}

export interface PathContact {
  limb: Limb;
  from: number;
  to: number;
  point: V3;
  normal: V3;
  surface: number;
  weight: number;
}

export interface Pose {
  t: number;
  /** Torso pitch forward and roll right, radians. */
  pitch: number;
  roll: number;
  stature: number;
}

export interface Path {
  verb: Verb;
  segments: Segment[];
  contacts: PathContact[];
  poses: Pose[];
  /** What the body is doing when the path ends. */
  exit: 'air' | 'ground' | 'hang';
  quality: number;
  /** Take-off error against the ideal, metres. */
  error: number;
}

export const pathTime = (p: Path): number => p.segments.reduce((t, s) => t + s.time, 0);

export function pathAt(path: Pick<Path, 'segments'>, t: number): State & { force: V3; support: Support } {
  let rest = t;
  for (const s of path.segments) {
    if (rest <= s.time) return { ...segState(s, rest), force: segForce(s, rest), support: s.support };
    rest -= s.time;
  }
  const last = path.segments[path.segments.length - 1] as Segment;
  return { ...segEnd(last), force: segForce(last, last.time), support: last.support };
}

export function poseAt(poses: readonly Pose[], t: number): Omit<Pose, 't'> {
  let a = poses[0] as Pose;
  for (const b of poses) {
    if (b.t > t) {
      const k = smooth((t - a.t) / Math.max(1e-6, b.t - a.t));
      return { pitch: lerp(a.pitch, b.pitch, k), roll: lerp(a.roll, b.roll, k), stature: lerp(a.stature, b.stature, k) };
    }
    a = b;
  }
  return a;
}

/** Vertical speed needed to change height by `dy` in `time` under gravity. */
export const riseSpeed = (dy: number, time: number): number => dy / time + (G * time) / 2;

/** Time to reach height difference `dy` on the way down after leaving at `vy`; null when it is out of reach. */
export function fallTime(vy: number, dy: number): number | null {
  const d = vy * vy - 2 * G * dy;
  return d < 0 ? null : (vy + Math.sqrt(d)) / G;
}
