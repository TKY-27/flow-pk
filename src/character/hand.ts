/**
 * Hands on real surfaces. A grip is worked out once per contact from the geometry around it: which way the palm faces,
 * how the hand sits on an edge, a bar or a plane, and how far each finger joint closes until it touches.
 */
import type { CollisionWorld, Rod } from '../sim/collision';
import type { V3 } from '../sim/vec';
import { clamp, DEG, frame, mix, Quaternion, ramp, reject, smooth, Vector3 } from './math';
import type { ArmRig, FingerRig, Pose } from './rig';

/** Degrees. 15 joint flexions (thumb first, knuckle to tip), then 5 spreads. */
export type Shape = Float32Array;
export const newShape = (): Shape => new Float32Array(20);

const shape = (thumb: number[], first: number[], step: number[], spread: number[]): Shape => {
  const s = newShape();
  s.set(thumb);
  for (let f = 1; f < 5; f++) for (let k = 0; k < 3; k++) s[f * 3 + k] = first[k]! + step[k]! * (f - 1);
  s.set(spread, 15);
  return s;
};
/** The hand of somebody who is not thinking about it: every finger a little more bent than its neighbour. */
export const LOOSE = shape([10, 14, 18], [16, 24, 12], [5, 6, 3], [4, 2, 0, -1, -3]);
/** Pulled in while running, without making a fist. */
export const RUNNING = shape([16, 24, 26], [34, 52, 28], [6, 5, 3], [0, 1, 0, 0, -1]);
export const OPEN = shape([-6, 4, 2], [-4, 9, 5], [2, 2, 1], [16, 8, 1, -6, -13]);
export const FIST = shape([19, 41, 38], [73, 103, 67], [-1, -1, 0], [-8, 0, 0, 0, 0]);
/** Around the grip of a handgun, index finger along the frame. */
export const PISTOL = (() => {
  const s = shape([22, 18, 8], [49, 83, 48], [-3, -3, 0], [-6, 0, 0, 0, 0]);
  s.set([12, 24, 16], 3);
  return s;
})();
/** The other hand, wrapped over the fingers of the first. */
export const SUPPORT = shape([14, 12, 6], [40, 66, 38], [0, 0, 0], [-2, 0, 0, 0, 0]);

const exact = (...degrees: number[]): Shape => new Float32Array(degrees);
/**
 * Holding a flat round can, 10 cm across and 3 cm high: fingers under it, thumb on the rim. Solved on the rig, with the
 * can's axis along the palm normal and its centre 6 cm beyond the knuckles, on the finger pads.
 */
export const CAN = exact(45, 17, 1, 7, 16, 8, 8, 18, 8, 9, 20, 8, 10, 22, 8, -9, 4, 1, -2, -5);
/** A small device in the fist, the thumb on the key at its top. */
export const KEY = exact(-13, 41, 55, 48, 74, 44, 52, 80, 48, 56, 82, 50, 60, 84, 50, 18, 0, 0, 0, 0);

const LIMIT = [[-42, 45], [-5, 60], [-10, 70], [-22, 88], [0, 108], [-4, 72]] as const;

export function mixShape(out: Shape, a: Shape, b: Shape, t: number): Shape {
  for (let i = 0; i < 20; i++) out[i] = a[i]! + (b[i]! - a[i]!) * t;
  return out;
}

const q1 = new Quaternion();
const q2 = new Quaternion();
/** Writes finger rotations into the pose. */
export function applyShape(pose: Pose, arm: ArmRig, s: Shape): void {
  arm.digits.forEach((d, f) => {
    for (let k = 0; k < 3; k++) {
      const q = pose.local[d.joints[k]!]!.setFromAxisAngle(d.flex[k]!, s[f * 3 + k]! * DEG);
      if (k === 0) q.multiply(q1.setFromAxisAngle(d.side, s[15 + f]! * DEG * -arm.sign));
    }
  });
}

export type GripKind = 'press' | 'hook' | 'wrap';

const up = new Vector3(0, 1, 0);
const a = new Vector3();
const b = new Vector3();
const c = new Vector3();
const d = new Vector3();
const e = new Vector3();
const g = new Vector3();
const v = (p: V3, out = new Vector3()): Vector3 => out.set(p.x, p.y, p.z);

/** One hand on one place. */
export class Grip {
  kind: GripKind = 'press';
  readonly point = new Vector3();
  readonly normal = new Vector3();
  /** Hand rotation and wrist position while the weight hangs under the hold (or for anything that is not an edge). */
  private readonly q = new Quaternion();
  private readonly wrist = new Vector3();
  /** The same once the body has come over the edge and presses down on it. */
  private readonly qOver = new Quaternion();
  private readonly wristOver = new Vector3();
  readonly shape = newShape();
  private rod: Rod | null = null;
  private digit = 5;
  /** From a horizontal edge towards the body. */
  private readonly out = new Vector3();

  constructor(private readonly arm: ArmRig, private readonly scale: number) {}

  /**
   * Reads the surface around a contact. `shoulder` is where the arm will come from and `forward` where the body is
   * heading. `under` says that the body hangs from this hold.
   */
  plan(world: CollisionWorld, point: V3, normal: V3, shoulder: Vector3, forward: Vector3, under: boolean): void {
    const { arm, scale } = this;
    v(point, this.point);
    v(normal, this.normal).normalize();
    this.digit = 0;
    this.shape.set(LOOSE);
    this.rod = this.findRod(world, point);
    const right = e.crossVectors(forward, up).normalize();
    a.copy(this.point).sub(shoulder);
    if (this.rod) {
      this.kind = 'wrap';
      const { rod } = this;
      const axis = b.set(rod.b.x - rod.a.x, rod.b.y - rod.a.y, rod.b.z - rod.a.z).normalize();
      const centre = c.set(rod.a.x, rod.a.y, rod.a.z);
      centre.addScaledVector(axis, d.copy(this.point).sub(centre).dot(axis));
      const from = reject(a, axis).normalize();
      const pushing = !under && a.y < -0.25 && Math.abs(axis.y) < 0.6;
      if (pushing) {
        // Leaning on a rail: palm along the arm, fingers over to the far side.
        d.copy(from);
        g.copy(forward);
        reject(reject(g, axis), d);
        if (g.lengthSq() < 1e-4) g.crossVectors(axis, d);
        g.normalize();
      } else {
        // Pulling: the fingers go on past the bar in line with the forearm and close round it.
        g.copy(from);
        d.crossVectors(axis, from).normalize();
        // Over the top of a rung in front, from behind over a bar above, from the side on a pole or a line ahead.
        const over = d.dot(forward) - 0.9 * d.y;
        const inward = d.dot(right) * -arm.sign;
        const sign = Math.abs(axis.y) > 0.6 || Math.abs(axis.dot(right)) < 0.4 ? inward : over;
        if (sign < 0) d.negate();
      }
      frame(this.q, g, d).multiply(arm.handRest);
      // The bar lies across the roots of the fingers.
      const sit = g.copy(arm.knuckle).addScaledVector(arm.fingers, -0.006 * scale).addScaledVector(arm.palm, rod.radius + 0.0125 * scale);
      this.wrist.copy(centre).sub(sit.applyQuaternion(this.q));
      this.qOver.copy(this.q);
      this.wristOver.copy(this.wrist);
      return;
    }

    const flat = this.normal.y > 0.6;
    // Fingers point the way the arm reaches, between that and the way the body goes, turned out a little.
    g.copy(a).normalize().multiplyScalar(0.6).add(forward).addScaledVector(right, arm.sign * 0.22);
    if (!flat) g.set(0, 1, 0).addScaledVector(right, arm.sign * 0.3).addScaledVector(a.normalize(), 0.4);
    reject(g, this.normal).normalize();
    d.copy(this.normal).negate();
    frame(this.qOver, g, d).multiply(arm.handRest);
    this.wristOver.copy(this.point).sub(b.copy(arm.palmPoint).applyQuaternion(this.qOver));
    this.q.copy(this.qOver);
    this.wrist.copy(this.wristOver);
    this.kind = 'press';
    if (!flat) return;

    // Is this the rim of something the body is below? Then the hand comes up from under it and hooks on.
    this.out.set(shoulder.x - this.point.x, 0, shoulder.z - this.point.z);
    // Who climbs faces the wall. In flight the shoulder may be reckoned to be past the edge already.
    if (under || this.out.lengthSq() < 1e-6) this.out.copy(forward).negate();
    this.out.normalize();
    const rim = this.rim(world);
    if (rim === null) return;
    if (rim < 0.06) {
      // The heel of the palm sits on the rim, not in the air before it.
      this.wristOver.addScaledVector(this.out, -(0.06 - rim) * 0.5);
      this.wrist.copy(this.wristOver);
    }
    if (!under) return;
    this.kind = 'hook';
    const face = c.copy(this.out);
    // Knuckles just under the rim in front of the wall, back of the hand towards the body, fingers up and over.
    g.copy(up).addScaledVector(face, -0.2).normalize();
    d.copy(face).negate();
    reject(d, g).normalize();
    frame(this.q, g, d).multiply(arm.handRest);
    const reach = arm.digits[2]!.bones[0].length();
    this.wrist.copy(this.point).addScaledVector(face, rim + 0.013 * scale);
    this.wrist.y -= reach * 0.72;
    this.wrist.sub(b.copy(arm.knuckle).applyQuaternion(this.q));
  }

  private findRod(world: CollisionWorld, point: V3): Rod | null {
    let best: Rod | null = null;
    let near = 0.035;
    for (const rod of world.rodsNear(point, 0.12)) {
      const s = Math.abs(rodDistance(rod, v(point, b)) - rod.radius);
      const inside = rodDistance(rod, b);
      const gap = Math.min(s, inside);
      if (rod.radius < 0.055 && gap < near) {
        near = gap;
        best = rod;
      }
    }
    return best;
  }

  /** Distance from the contact back to where the surface ends, or null when it goes on. */
  private rim(world: CollisionWorld): number | null {
    for (let s = 0.02; s <= 0.13; s += 0.02) {
      const hit = world.raycast({ x: this.point.x + this.out.x * s, y: this.point.y + 0.05, z: this.point.z + this.out.z * s }, { x: 0, y: -1, z: 0 }, 0.1);
      if (!hit) return s - 0.01;
    }
    return null;
  }

  /** Where the hand has to be. `shoulder` decides how far an edge grip has turned over into a press. */
  place(shoulder: Vector3, wrist: Vector3, q: Quaternion): void {
    if (this.kind !== 'hook') {
      wrist.copy(this.wrist);
      q.copy(this.q);
      return;
    }
    const over = smooth((shoulder.y - this.point.y + 0.12) / 0.4);
    q.slerpQuaternions(this.q, this.qOver, over);
    // The knuckles roll over the rim, so they are what moves on a short arc.
    wrist.lerpVectors(this.wrist, this.wristOver, over).addScaledVector(this.out, 0.05 * Math.sin(Math.PI * over));
  }

  /** Follows a hold that travels with the body, as in a slide. */
  shift(to: Vector3): void {
    a.copy(to).sub(this.point);
    this.point.add(a);
    this.wrist.add(a);
    this.wristOver.add(a);
  }

  /** Closes one more finger. Called once per frame while the hand is still on its way, so the cost is spread. */
  refine(world: CollisionWorld, all = false): void {
    while (this.digit < 5) {
      this.close(world, this.digit++);
      if (!all) return;
    }
  }

  private close(world: CollisionWorld, f: number): void {
    const { arm, shape: s } = this;
    const digit = arm.digits[f] as FingerRig;
    const thumb = f === 0;
    const wrap = this.kind === 'wrap';
    const open = wrap ? (thumb ? 0 : -6) : this.kind === 'hook' ? -4 : thumb ? -42 : -18;
    s[15 + f] = thumb ? (wrap ? -6 : this.kind === 'hook' ? 2 : 24) : (2 - f) * (wrap ? 0.6 : this.kind === 'hook' ? 1.6 : 4.5) + (thumb ? 0 : 1);
    const turn = q1.copy(this.q);
    const at = a.copy(digit.root).applyQuaternion(this.q).add(this.wrist);
    let touched = false;
    for (let k = 0; k < 3; k++) {
      const [lo, hi] = LIMIT[(thumb ? 0 : 3) + k]!;
      const first = k === 0 ? Math.max(lo, open) : Math.max(lo, 0);
      const last = wrap || this.kind === 'hook' ? hi : thumb ? 10 : k === 0 ? 34 : 38;
      const side = k === 0 ? s[15 + f]! * DEG * -arm.sign : 0;
      const tip = (angle: number): Vector3 => {
        q2.setFromAxisAngle(digit.flex[k]!, angle * DEG);
        if (side) q2.multiply(q3.setFromAxisAngle(digit.side, side));
        q2.premultiply(turn);
        return c.copy(digit.bones[k]!).applyQuaternion(q2);
      };
      const free = (angle: number): boolean => {
        const bone = tip(angle);
        const end = d.copy(at).add(bone);
        const half = g.copy(at).addScaledVector(bone, 0.55);
        return this.gap(world, end) > digit.radius && this.gap(world, half) > digit.radius;
      };
      let angle = first;
      let hit = !free(angle);
      while (!hit && angle < last) {
        const next = Math.min(last, angle + 14);
        if (free(next)) angle = next;
        else {
          let low = angle;
          let high = next;
          for (let i = 0; i < 3; i++) {
            const m = (low + high) / 2;
            if (free(m)) low = m;
            else high = m;
          }
          angle = low;
          hit = true;
        }
      }
      touched ||= hit;
      s[f * 3 + k] = angle;
      at.add(tip(angle));
      turn.copy(q2);
    }
    // Nothing there to hold: the finger stays as relaxed as the rest of the hand.
    if (!touched) for (let k = 0; k < 3; k++) s[f * 3 + k] = mix(LOOSE[f * 3 + k]!, OPEN[f * 3 + k]!, 0.4);
  }

  private gap(world: CollisionWorld, p: Vector3): number {
    const near = world.closest(p, 0.03);
    let best = near ? near.dist : Infinity;
    if (this.rod) best = Math.min(best, rodDistance(this.rod, p) - this.rod.radius);
    // On a plane, below is below: the mesh alone cannot tell which side a fingertip is on.
    if (this.kind === 'press') best = Math.min(best, r1.copy(p).sub(this.point).dot(this.normal));
    return best;
  }
}

const q3 = new Quaternion();
const r1 = new Vector3();
const r2 = new Vector3();
function rodDistance(rod: Rod, p: Vector3): number {
  r1.set(rod.b.x - rod.a.x, rod.b.y - rod.a.y, rod.b.z - rod.a.z);
  r2.set(p.x - rod.a.x, p.y - rod.a.y, p.z - rod.a.z);
  const t = clamp(r2.dot(r1) / Math.max(1e-9, r1.lengthSq()), 0, 1);
  return r2.addScaledVector(r1, -t).length();
}

/** How far the fingers have opened for a hold, 0..1, as a hand reaches: widest two thirds of the way. */
export const aperture = (w: number): number => ramp(w, 0.05, 0.6) * (1 - ramp(w, 0.86, 1));
