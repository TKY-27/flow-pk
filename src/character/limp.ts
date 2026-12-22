/** Lays the skeleton over the fifteen points of the simulated ragdoll, and leads back into animation while getting up. */
import { RAGDOLL_POINTS, type Ragdoll } from '../sim/pursuit/contract';
import { LOOSE, applyShape, mixShape, newShape, OPEN } from './hand';
import { DEG, ease, frame, fromAxes, Quaternion, reject, Vector3, X } from './math';
import { type Motion, TRUNK } from './motion';
import { JOINTS, PARENTS, type Side, SIDES } from './rig';

type Name = (typeof RAGDOLL_POINTS)[number];
const index = Object.fromEntries(RAGDOLL_POINTS.map((n, i) => [n, i])) as Record<Name, number>;

const x = new Vector3();
const y = new Vector3();
const z = new Vector3();
const d = new Vector3();
const e = new Vector3();
const h = new Vector3();
const q = new Quaternion();
const shape = newShape();

export class Limp {
  private readonly p = RAGDOLL_POINTS.map(() => new Vector3());
  /** World rotations of the lying body, in joint order. */
  private readonly q = JOINTS.map(() => new Quaternion());
  private readonly root = new Vector3();

  constructor(private readonly motion: Motion) {}

  private at(n: Name): Vector3 {
    return this.p[index[n]]!;
  }

  /** Call after `Motion.update`. Replaces or blends the pose in place. */
  apply(doll: Ragdoll): void {
    for (let i = 0; i < this.p.length; i++) this.p[i]!.fromArray(doll.points, i * 3);
    this.solve(doll.tone);
    const { pose, rig, arms } = this.motion;
    // Rotations are blended and the bones strung together again, so nobody changes length on the way up.
    // The animation below is already in a crouch by the time it takes over.
    const w = doll.weight >= 1 ? 1 : ease((doll.weight - 0.3) / 0.7);
    pose.p[TRUNK.hips]!.lerp(this.root, w);
    pose.p[TRUNK.root]!.copy(pose.p[TRUNK.hips]!).sub(rig.offsets[TRUNK.hips]!);
    for (const j of DRIVEN) {
      pose.q[j]!.slerp(this.q[j]!, w);
      if (j !== TRUNK.hips) pose.place(rig, j);
    }
    for (const side of SIDES) {
      const arm = arms[side];
      mixShape(shape, LOOSE, OPEN, 0.25 * doll.tone);
      mixShape(arm.shape, arm.shape, shape, w);
      applyShape(pose, arm.rig, arm.shape);
    }
  }

  private solve(tone: number): void {
    const { rig } = this.motion;
    const pelvis = this.at('pelvis');
    const chest = this.at('chest');
    const basis = (out: Quaternion, right: Vector3, up: Vector3): Quaternion => {
      y.copy(up).normalize();
      x.copy(right);
      reject(x, y).normalize();
      z.crossVectors(x, y);
      return fromAxes(out, x, y, z);
    };
    const hips = basis(this.q[TRUNK.hips]!, d.copy(this.at('rightHip')).sub(this.at('leftHip')), e.copy(chest).sub(pelvis));
    const top = basis(this.q[TRUNK.chest]!, d.copy(this.at('rightShoulder')).sub(this.at('leftShoulder')), e.copy(chest).sub(pelvis).normalize().multiplyScalar(0.6).add(h.copy(this.at('head')).sub(chest).normalize().multiplyScalar(0.4)));
    const head = basis(this.q[TRUNK.head]!, d.set(1, 0, 0).applyQuaternion(top), e.copy(this.at('head')).sub(chest).normalize().add(h.set(0, 0.8, 0).applyQuaternion(top)));
    TRUNK.spine.forEach((j, i) => this.q[j]!.slerpQuaternions(hips, top, [0.2, 0.45, 0.75][i]!));
    this.q[TRUNK.neck]!.slerpQuaternions(top, head, 0.45);
    // The joint of the hips lies a little under the middle that physics moves.
    this.root.copy(pelvis);

    for (const side of SIDES) {
      const arm = rig.arms[side];
      const name = (part: string): Name => `${side}${part}` as Name;
      this.q[arm.shoulder]!.copy(top);
      const upper = d.copy(this.at(name('Elbow'))).sub(this.at(name('Shoulder')));
      const fore = e.copy(this.at(name('Hand'))).sub(this.at(name('Elbow')));
      // Bends the way elbows bend; when it is straight, about the axis across the chest.
      h.crossVectors(upper, fore);
      if (h.lengthSq() < 1e-5) h.set(1, 0, 0).applyQuaternion(top);
      frame(this.q[arm.upper]!, upper, h).multiply(arm.upperRest);
      frame(this.q[arm.fore]!, fore, h).multiply(arm.foreRest);
      // A limp hand follows the forearm, palm turned in, and droops.
      z.copy(h).normalize().multiplyScalar(-arm.sign);
      x.copy(fore).normalize().addScaledVector(z, 0.25 * (1 - tone));
      frame(this.q[arm.hand]!, x, z).multiply(arm.handRest);

      const leg = rig.legs[side];
      const thigh = d.copy(this.at(name('Knee'))).sub(this.at(name('Hip')));
      const calf = e.copy(this.at(name('Foot'))).sub(this.at(name('Knee')));
      h.crossVectors(thigh, calf);
      const across = z.set(-1, 0, 0).applyQuaternion(hips);
      // A knee that physics bent the wrong way is drawn straight rather than broken.
      if (h.dot(across) < 0 || h.lengthSq() < 1e-4) h.copy(across);
      frame(this.q[leg.thigh]!, thigh, h).multiply(leg.thighRest);
      const shin = frame(this.q[leg.calf]!, calf, h).multiply(leg.calfRest);
      this.q[leg.foot]!.copy(shin).multiply(q.setFromAxisAngle(X, -(12 + 26 * (1 - tone)) * DEG));
      this.q[leg.toes]!.copy(this.q[leg.foot]!);
    }
  }
}

/** Every joint but the fingers, the rolls and the face, parents first. */
const DRIVEN = [TRUNK.hips, ...TRUNK.spine, TRUNK.chest, TRUNK.neck, TRUNK.head, ...SIDES.flatMap((s: Side) => ['Shoulder', 'UpperArm', 'Forearm', 'Hand', 'Thigh', 'Calf', 'Foot', 'Toes'].map((n) => JOINTS.indexOf(s + n)))].sort((a, b) => a - b);
if (DRIVEN.some((j) => j < 0 || PARENTS[j]! > j)) throw new Error('Joints are not listed parents first');
