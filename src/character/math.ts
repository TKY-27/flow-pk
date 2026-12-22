/** Small math kit of the pose engine. Everything writes into its first argument or into `this`, so a frame allocates next to nothing. */
import { Quaternion, Vector3 } from 'three/webgpu';

export { Quaternion, Vector3 };
export const DEG = Math.PI / 180;
export const X = new Vector3(1, 0, 0);
export const Y = new Vector3(0, 1, 0);
export const Z = new Vector3(0, 0, 1);

export const clamp = (x: number, lo: number, hi: number): number => (x < lo ? lo : x > hi ? hi : x);
export const clamp01 = (x: number): number => clamp(x, 0, 1);
export const mix = (a: number, b: number, t: number): number => a + (b - a) * t;
/** Minimum-jerk step from 0 to 1. */
export const ease = (x: number): number => {
  const t = clamp01(x);
  return t * t * t * (10 + t * (6 * t - 15));
};
export const smooth = (x: number): number => {
  const t = clamp01(x);
  return t * t * (3 - 2 * t);
};
export const ramp = (x: number, from: number, to: number): number => smooth((x - from) / (to - from));
export const wrap = (a: number): number => a - 2 * Math.PI * Math.round(a / (2 * Math.PI));

/** Smooth curve through evenly or unevenly spaced keys `[x, y]`, flat at both ends. */
export function curve(keys: readonly (readonly [number, number])[], x: number): number {
  const n = keys.length;
  if (x <= keys[0]![0]) return keys[0]![1];
  if (x >= keys[n - 1]![0]) return keys[n - 1]![1];
  let i = 1;
  while (keys[i]![0] < x) i++;
  const [x0, y0] = keys[i - 1]!;
  const [x1, y1] = keys[i]!;
  const h = x1 - x0;
  const slope = (k: number): number => (k <= 0 || k >= n - 1 ? 0 : (keys[k + 1]![1] - keys[k - 1]![1]) / (keys[k + 1]![0] - keys[k - 1]![0]));
  const t = (x - x0) / h;
  const t2 = t * t;
  const t3 = t2 * t;
  return (2 * t3 - 3 * t2 + 1) * y0 + (t3 - 2 * t2 + t) * h * slope(i - 1) + (3 * t2 - 2 * t3) * y1 + (t3 - t2) * h * slope(i);
}

/** Quaternion of the rotation whose columns are the orthonormal axes x, y, z. */
export function fromAxes(out: Quaternion, x: Vector3, y: Vector3, z: Vector3): Quaternion {
  const trace = x.x + y.y + z.z;
  if (trace > 0) {
    const s = 0.5 / Math.sqrt(trace + 1);
    return out.set((y.z - z.y) * s, (z.x - x.z) * s, (x.y - y.x) * s, 0.25 / s);
  }
  if (x.x > y.y && x.x > z.z) {
    const s = 2 * Math.sqrt(1 + x.x - y.y - z.z);
    return out.set(0.25 * s, (y.x + x.y) / s, (z.x + x.z) / s, (y.z - z.y) / s);
  }
  if (y.y > z.z) {
    const s = 2 * Math.sqrt(1 + y.y - x.x - z.z);
    return out.set((y.x + x.y) / s, 0.25 * s, (z.y + y.z) / s, (z.x - x.z) / s);
  }
  const s = 2 * Math.sqrt(1 + z.z - x.x - y.y);
  return out.set((z.x + x.z) / s, (z.y + y.z) / s, 0.25 * s, (x.y - y.x) / s);
}

const u = new Vector3();
const v = new Vector3();
const w = new Vector3();
/** Rotation that takes the x axis to `along` and the y axis as close to `side` as it can be. */
export function frame(out: Quaternion, along: Vector3, side: Vector3): Quaternion {
  u.copy(along).normalize();
  v.copy(side).addScaledVector(u, -side.dot(u));
  if (v.lengthSq() < 1e-10) v.set(u.y, u.z, u.x).addScaledVector(u, -(u.x * u.y + u.y * u.z + u.z * u.x));
  v.normalize();
  w.crossVectors(u, v);
  return fromAxes(out, u, v, w);
}

/** The part of `a` perpendicular to unit `n`, in place. */
export const reject = (a: Vector3, n: Vector3): Vector3 => a.addScaledVector(n, -a.dot(n));

export function clampLength(a: Vector3, max: number): Vector3 {
  const l = a.length();
  return l > max ? a.multiplyScalar(max / l) : a;
}

/** Shortens `a` so that it approaches `max` smoothly instead of hitting it. Below `soft * max` it is untouched. */
export function softLimit(a: Vector3, max: number, soft = 0.9): Vector3 {
  const l = a.length();
  const knee = max * soft;
  if (l <= knee) return a;
  const room = max - knee;
  return a.multiplyScalar((knee + room * (1 - Math.exp(-(l - knee) / room))) / l);
}

/** Critically damped follower with exact integration, so any frame rate gives the same motion. */
export class Follow1 {
  v = 0;
  private fresh = true;
  constructor(public x = 0) {}
  to(target: number, omega: number, dt: number): number {
    if (this.fresh) {
      this.fresh = false;
      this.x = target;
    }
    const d = this.x - target;
    const k = this.v + omega * d;
    const e = Math.exp(-omega * dt);
    this.x = target + (d + k * dt) * e;
    this.v = (this.v - omega * k * dt) * e;
    return this.x;
  }
  reset(): void {
    this.fresh = true;
    this.v = 0;
  }
}

/** Carries a jump of a target over into a smooth motion: starts as the difference and dies away with its velocity kept. */
export class Carry {
  readonly x = new Vector3();
  readonly v = new Vector3();
  omega = 14;
  start(offset: Vector3, velocity: Vector3, omega: number): void {
    this.x.copy(offset);
    this.v.copy(velocity);
    this.omega = omega;
  }
  step(dt: number): Vector3 {
    const { x, v: vel, omega } = this;
    const e = Math.exp(-omega * dt);
    u.copy(vel).addScaledVector(x, omega);
    x.addScaledVector(u, dt).multiplyScalar(e);
    vel.addScaledVector(u, -omega * dt).multiplyScalar(e);
    return x;
  }
  clear(): void {
    this.x.set(0, 0, 0);
    this.v.set(0, 0, 0);
  }
}

const IDENTITY = new Quaternion();
/** The same for a rotation. */
export class CarryTurn {
  readonly q = new Quaternion();
  private t = 1;
  private time = 0.2;
  private readonly from = new Quaternion();
  /** `offset` turns the new target into the old one. */
  start(offset: Quaternion, time: number): void {
    this.from.copy(offset);
    if (this.from.w < 0) this.from.set(-this.from.x, -this.from.y, -this.from.z, -this.from.w);
    this.t = 0;
    this.time = time;
  }
  step(dt: number): Quaternion {
    if (this.t >= 1) return this.q.identity();
    this.t = Math.min(1, this.t + dt / this.time);
    return this.q.slerpQuaternions(this.from, IDENTITY, ease(this.t));
  }
}

/** Three-axis damped oscillator: soft parts and loose limbs that lag behind the trunk. */
export class Sway {
  readonly x = new Vector3();
  private readonly v = new Vector3();
  constructor(
    private readonly omega: number,
    private readonly damping: number,
  ) {}
  /** Adds speed at once, as a blow does. */
  hit(x: number, y: number, z: number): void {
    this.v.x += x;
    this.v.y += y;
    this.v.z += z;
  }
  step(ax: number, ay: number, az: number, dt: number): Vector3 {
    // Implicit in the velocity, so large steps stay stable.
    const n = Math.max(1, Math.ceil(dt * 120));
    const h = dt / n;
    const k = this.omega * this.omega;
    const c = 2 * this.damping * this.omega;
    const d = 1 / (1 + h * c + h * h * k);
    const { x, v: vel } = this;
    for (let i = 0; i < n; i++) {
      vel.set((vel.x + h * (ax - k * x.x)) * d, (vel.y + h * (ay - k * x.y)) * d, (vel.z + h * (az - k * x.z)) * d);
      x.addScaledVector(vel, h);
    }
    return x;
  }
}

/** Smooth noise in −1..1 at about one swing per unit of `t`, different for every `seed`. */
export function drift(t: number, seed: number): number {
  return 0.6 * Math.sin(2 * Math.PI * t + seed * 2.4) + 0.4 * Math.sin(2 * Math.PI * t * 1.71 + seed * 5.1);
}
