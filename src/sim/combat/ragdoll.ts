import * as M from '../../core/exact';
import type { CollisionWorld } from '../collision';
import { DT } from '../contract';
import { type BodyPart, RAGDOLL_POINTS } from '../pursuit/contract';
import { surfaceProps } from '../surfaces';
import { G } from '../tuning';
import { mad, v3, yawDir, yawRight, type V3 } from '../vec';

const N = RAGDOLL_POINTS.length;
type Name = (typeof RAGDOLL_POINTS)[number];
const at = (n: Name): number => RAGDOLL_POINTS.indexOf(n);

const RADIUS = [0.13, 0.14, 0.1, 0.07, 0.07, 0.05, 0.05, 0.05, 0.05, 0.1, 0.1, 0.06, 0.06, 0.05, 0.05];
/** Kilograms carried by each joint. 78 kg together. */
const MASS = [16, 20, 5.5, 3, 3, 2, 2, 1.2, 1.2, 5, 5, 4, 4, 3, 3];

const BONE = (a: Name, b: Name, length: number, stiff = 1): readonly [number, number, number, number] => [at(a), at(b), length, stiff];
/** Bones first, then braces that keep the trunk a trunk. */
const BONES = [
  BONE('pelvis', 'chest', 0.42), BONE('chest', 'head', 0.32), BONE('chest', 'leftShoulder', 0.21), BONE('chest', 'rightShoulder', 0.21),
  BONE('leftShoulder', 'leftElbow', 0.29), BONE('rightShoulder', 'rightElbow', 0.29), BONE('leftElbow', 'leftHand', 0.27), BONE('rightElbow', 'rightHand', 0.27),
  BONE('pelvis', 'leftHip', 0.12), BONE('pelvis', 'rightHip', 0.12), BONE('leftHip', 'leftKnee', 0.43), BONE('rightHip', 'rightKnee', 0.43),
  BONE('leftKnee', 'leftFoot', 0.44), BONE('rightKnee', 'rightFoot', 0.44),
  BONE('leftShoulder', 'rightShoulder', 0.4), BONE('leftHip', 'rightHip', 0.23), BONE('leftShoulder', 'leftHip', 0.45), BONE('rightShoulder', 'rightHip', 0.45),
  BONE('leftShoulder', 'rightHip', 0.54), BONE('rightShoulder', 'leftHip', 0.54), BONE('head', 'leftShoulder', 0.37, 0.4), BONE('head', 'rightShoulder', 0.37, 0.4),
];
/** Pairs that may not come closer: the limits of neck, elbows, hips and knees without angles. */
const APART = [
  ['head', 'pelvis', 0.46], ['leftHand', 'leftShoulder', 0.2], ['rightHand', 'rightShoulder', 0.2], ['leftFoot', 'leftHip', 0.3], ['rightFoot', 'rightHip', 0.3],
  ['leftKnee', 'chest', 0.32], ['rightKnee', 'chest', 0.32], ['leftKnee', 'rightKnee', 0.13], ['leftFoot', 'rightFoot', 0.11], ['leftHand', 'pelvis', 0.16], ['rightHand', 'pelvis', 0.16],
].map(([a, b, d]) => [at(a as Name), at(b as Name), d as number] as const);

/** Standing or folded pose around a centre of mass, in the frame of the chest. */
const POSE: readonly (readonly [right: number, up: number, forward: number])[] = [
  [0, -0.02, 0], [0, 0.4, 0.02], [0, 0.71, 0.05], [-0.2, 0.42, 0], [0.2, 0.42, 0], [-0.3, 0.16, -0.05], [0.3, 0.16, -0.05], [-0.28, -0.04, 0.14], [0.28, -0.04, 0.14],
  [-0.115, -0.06, 0], [0.115, -0.06, 0], [-0.12, -0.48, 0.06], [0.12, -0.48, 0.06], [-0.13, -0.91, 0], [0.13, -0.91, 0],
];

const PART_POINTS: Readonly<Record<BodyPart, readonly number[]>> = {
  head: [at('head')],
  chest: [at('chest'), at('leftShoulder'), at('rightShoulder')],
  belly: [at('pelvis')],
  leftArm: [at('leftElbow'), at('leftHand')],
  rightArm: [at('rightElbow'), at('rightHand')],
  leftLeg: [at('leftKnee'), at('leftFoot')],
  rightLeg: [at('rightKnee'), at('rightFoot')],
};

/**
 * A falling body as fifteen joints with real distances and weights, moved by positions. Muscle tone pulls it towards
 * a guarded, curled pose, so people protect themselves instead of flopping, and fades when they are out.
 */
export class RagdollBody {
  readonly p = new Float64Array(N * 3);
  private readonly before = new Float64Array(N * 3);
  readonly shown = new Float32Array(N * 3);
  tone: number;
  asleep = false;
  /** Seconds since the body last moved noticeably. */
  still = 0;
  time = 0;
  /** Hardest contact of the last tick, m/s, and where. */
  hit: { speed: number; at: V3; surface: number } | null = null;

  constructor(com: V3, velocity: V3, yaw: number, pitch: number, stature: number, tone: number) {
    this.tone = tone;
    const f = yawDir(yaw);
    const r = yawRight(yaw);
    const cp = M.cos(pitch);
    const sp = M.sin(pitch);
    for (let i = 0; i < N; i++) {
      const [x, y0, z0] = POSE[i]!;
      const y1 = y0 * (y0 < 0 ? stature : 1);
      const y = y1 * cp - z0 * sp;
      const z = y1 * sp + z0 * cp;
      const q = [com.x + r.x * x + f.x * z, com.y + y, com.z + r.z * x + f.z * z];
      for (let k = 0; k < 3; k++) {
        this.p[i * 3 + k] = q[k]!;
        this.before[i * 3 + k] = q[k]! - [velocity.x, velocity.y, velocity.z][k]! * DT;
      }
    }
    this.shown.set(this.p);
  }

  point(i: number): V3 {
    return v3(this.p[i * 3], this.p[i * 3 + 1], this.p[i * 3 + 2]);
  }
  get pelvis(): V3 {
    return this.point(0);
  }
  get velocity(): V3 {
    return mad(v3(), v3(this.p[0]! - this.before[0]!, this.p[1]! - this.before[1]!, this.p[2]! - this.before[2]!), 1 / DT);
  }
  get prone(): boolean {
    // Front of the trunk from shoulders and spine.
    const c = this.point(1);
    const l = this.point(3);
    const r = this.point(4);
    const h = this.point(0);
    const ax = r.x - l.x, az = r.z - l.z;
    const ux = c.x - h.x, uz = c.z - h.z;
    // Vertical part of up × right, which is where the chest points.
    return ax * uz - az * ux < 0;
  }

  /** Momentum in kg m/s at one part. Spreads through the bones by itself. */
  push(part: BodyPart, impulse: V3): void {
    const points = PART_POINTS[part];
    this.asleep = false;
    this.still = 0;
    for (const i of points) {
      const s = DT / (MASS[i]! * points.length);
      this.before[i * 3]! -= impulse.x * s;
      this.before[i * 3 + 1]! -= impulse.y * s;
      this.before[i * 3 + 2]! -= impulse.z * s;
    }
  }

  step(world: CollisionWorld): void {
    this.hit = null;
    this.time += DT;
    if (this.asleep) return;
    const { p, before } = this;
    const old = Float64Array.from(p);
    for (let i = 0; i < N * 3; i++) {
      const v = (p[i]! - before[i]!) * 0.9995;
      p[i] = p[i]! + v - (i % 3 === 1 ? G * DT * DT : 0);
    }
    if (this.tone > 0) this.guard();
    for (let k = 0; k < 6; k++) {
      for (const [a, b, d, stiff] of BONES) this.pull(a, b, d, stiff);
      for (const [a, b, d] of APART) if (this.distance(a, b) < d) this.pull(a, b, d, 0.6);
    }
    let moving = 0;
    for (let i = 0; i < N; i++) {
      this.collide(world, old, i);
      for (let k = 0; k < 3; k++) {
        before[i * 3 + k] = old[i * 3 + k]!;
        moving = Math.max(moving, Math.abs(p[i * 3 + k]! - old[i * 3 + k]!));
      }
    }
    this.still = moving < 0.12 * DT ? this.still + DT : moving < 0.5 * DT ? this.still : 0;
    if (this.still > 0.5) this.asleep = true;
    this.shown.set(p);
  }

  /** Knees up, chin in, hands in front: what a person does while falling. */
  private guard(): void {
    const w = this.tone * 0.006;
    this.pull(at('leftHand'), at('head'), 0.34, w);
    this.pull(at('rightHand'), at('head'), 0.34, w);
    this.pull(at('leftFoot'), at('leftHip'), 0.7, w);
    this.pull(at('rightFoot'), at('rightHip'), 0.7, w);
    this.pull(at('leftKnee'), at('chest'), 0.62, w);
    this.pull(at('rightKnee'), at('chest'), 0.62, w);
  }

  private distance(a: number, b: number): number {
    const { p } = this;
    return Math.hypot(p[a * 3]! - p[b * 3]!, p[a * 3 + 1]! - p[b * 3 + 1]!, p[a * 3 + 2]! - p[b * 3 + 2]!);
  }

  private pull(a: number, b: number, d: number, stiff: number): void {
    const { p } = this;
    const dx = p[b * 3]! - p[a * 3]!;
    const dy = p[b * 3 + 1]! - p[a * 3 + 1]!;
    const dz = p[b * 3 + 2]! - p[a * 3 + 2]!;
    const l = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1e-6;
    const ma = 1 / MASS[a]!;
    const mb = 1 / MASS[b]!;
    const s = (stiff * (l - d)) / (l * (ma + mb));
    p[a * 3]! += dx * s * ma;
    p[a * 3 + 1]! += dy * s * ma;
    p[a * 3 + 2]! += dz * s * ma;
    p[b * 3]! -= dx * s * mb;
    p[b * 3 + 1]! -= dy * s * mb;
    p[b * 3 + 2]! -= dz * s * mb;
  }

  /** Moves a joint from its old place to the new one, stopping at surfaces and rubbing along them. */
  private collide(world: CollisionWorld, old: Float64Array, i: number): void {
    const { p } = this;
    const r = RADIUS[i]!;
    const a = v3(old[i * 3], old[i * 3 + 1], old[i * 3 + 2]);
    const d = v3(p[i * 3]! - a.x, p[i * 3 + 1]! - a.y, p[i * 3 + 2]! - a.z);
    const length = Math.hypot(d.x, d.y, d.z);
    if (length < 1e-7) return;
    const hit = world.sweep(a, a, r, d);
    if (!hit) return;
    const n = hit.normal;
    const into = -(d.x * n.x + d.y * n.y + d.z * n.z);
    const speed = into / DT;
    if (!this.hit || speed > this.hit.speed) this.hit = { speed, at: hit.point, surface: hit.surface };
    const t = Math.max(0, hit.dist - 0.001) / length;
    // What is left of the move slides along the surface, less friction.
    const rx = d.x * (1 - t) + n.x * into * (1 - t);
    const ry = d.y * (1 - t) + n.y * into * (1 - t);
    const rz = d.z * (1 - t) + n.z * into * (1 - t);
    const slide = Math.hypot(rx, ry, rz);
    const keep = slide > 1e-9 ? Math.max(0, 1 - ((surfaceProps(hit.surface).cloth * into * (1 - t)) / slide) * 1.6) : 0;
    const q = v3(a.x + d.x * t, a.y + d.y * t, a.z + d.z * t);
    const rest = v3(rx * keep, ry * keep, rz * keep);
    const again = slide * keep > 1e-7 ? world.sweep(q, q, r, rest) : null;
    const s = again ? Math.max(0, again.dist - 0.001) / Math.hypot(rest.x, rest.y, rest.z) : 1;
    p[i * 3] = q.x + rest.x * s;
    p[i * 3 + 1] = q.y + rest.y * s;
    p[i * 3 + 2] = q.z + rest.z * s;
  }
}
