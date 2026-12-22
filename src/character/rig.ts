/**
 * The skeleton as the pose engine sees it. Works without a renderer, so motion can be measured in Node.
 * Every rest rotation is the identity in model space: a joint's world rotation maps rest directions straight to the world.
 */
import skeleton from './assets/skeleton.json';
import { fromAxes, frame, Quaternion, Vector3 } from './math';

export const JOINTS: readonly string[] = skeleton.joints;
export const PARENTS: readonly number[] = skeleton.parents;
const index = new Map(JOINTS.map((n, i) => [n, i]));
export const jointIndex = (name: string): number => {
  const i = index.get(name);
  if (i === undefined) throw new Error(`No joint "${name}"`);
  return i;
};

export type Side = 'left' | 'right';
export const SIDES: readonly Side[] = ['left', 'right'];
/** −1 left, +1 right: the model faces −Z, so its right is +X. */
export const signOf = (side: Side): -1 | 1 => (side === 'left' ? -1 : 1);

export const FINGERS = ['Thumb', 'Index', 'Middle', 'Ring', 'Pinky'] as const;

/** Rest offsets of all joints from their parents, metres, xyz in the order of `JOINTS`. */
export type Offsets = ArrayLike<number>;

const axis = (name: string, key: 'bone' | 'flex'): Vector3 => new Vector3().fromArray((skeleton.axes as Record<string, { bone: number[]; flex: number[] }>)[name]![key]);

export interface FingerRig {
  joints: [number, number, number];
  /** Knuckle in the space of the hand. */
  root: Vector3;
  /** Bone vectors of the three phalanges. */
  bones: [Vector3, Vector3, Vector3];
  flex: [Vector3, Vector3, Vector3];
  /** Axis that spreads the finger away from the middle one. */
  side: Vector3;
  radius: number;
}

export interface ArmRig {
  side: Side;
  sign: -1 | 1;
  shoulder: number;
  upper: number;
  fore: number;
  hand: number;
  upperLength: number;
  foreLength: number;
  /** Rest frames (bone, hinge), inverted, to turn wanted directions into joint rotations. */
  upperRest: Quaternion;
  foreRest: Quaternion;
  /** Rest frame (fingers, palm) of the hand, inverted. */
  handRest: Quaternion;
  /** In hand space: along the fingers, out of the palm, and towards the thumb. */
  fingers: Vector3;
  palm: Vector3;
  thumbward: Vector3;
  /** Middle of the palm's skin, in hand space. */
  palmPoint: Vector3;
  /** Knuckle of the middle finger, in hand space. */
  knuckle: Vector3;
  digits: FingerRig[];
}

export interface LegRig {
  side: Side;
  sign: -1 | 1;
  thigh: number;
  calf: number;
  foot: number;
  toes: number;
  thighLength: number;
  calfLength: number;
  thighRest: Quaternion;
  calfRest: Quaternion;
  /** In foot space, from the ankle: the toe joint, the sole under the ball, and the back of the heel on the ground. */
  toeJoint: Vector3;
  ball: Vector3;
  heel: Vector3;
}

export class Rig {
  readonly offsets: Vector3[];
  readonly arms: Record<Side, ArmRig>;
  readonly legs: Record<Side, LegRig>;
  /** Eye centre in the space of the head. */
  readonly eye: Vector3;
  /** Heights of eyes and hip joints over the ground, standing. */
  readonly eyeHeight: number;
  readonly hipHeight: number;

  constructor(offsets: Offsets, readonly scale = 1) {
    this.offsets = JOINTS.map((_, i) => new Vector3(offsets[i * 3], offsets[i * 3 + 1], offsets[i * 3 + 2]).multiplyScalar(scale));
    const at = JOINTS.map(() => new Vector3());
    this.offsets.forEach((o, i) => {
      if (PARENTS[i]! >= 0) at[i]!.copy(at[PARENTS[i]!]!);
      at[i]!.add(o);
    });
    const l = jointIndex('leftEye');
    const r = jointIndex('rightEye');
    this.eye = this.offsets[l]!.clone().add(this.offsets[r]!).multiplyScalar(0.5);
    this.eyeHeight = at[l]!.y;
    this.hipHeight = at[jointIndex('leftThigh')]!.y;
    this.arms = { left: this.arm('left'), right: this.arm('right') };
    this.legs = { left: this.leg('left', at), right: this.leg('right', at) };
  }

  private rest(name: string, bone: Vector3): Quaternion {
    return frame(new Quaternion(), bone, axis(name, 'flex')).invert();
  }

  private arm(side: Side): ArmRig {
    const j = (n: string): number => jointIndex(side + n);
    const o = (n: string): Vector3 => this.offsets[j(n)]!;
    const fingers = axis(`${side}Hand`, 'bone');
    // Curling about `flex` moves the fingertips towards the palm.
    const palm = new Vector3().crossVectors(axis(`${side}Hand`, 'flex'), fingers).normalize();
    const knuckle = o('Middle1').clone();
    const thumbward = o('Index1').clone().sub(o('Pinky1'));
    thumbward.addScaledVector(fingers, -thumbward.dot(fingers)).addScaledVector(palm, -thumbward.dot(palm)).normalize();
    const digits = FINGERS.map((f): FingerRig => {
      const joints = [1, 2, 3].map((k) => j(`${f}${k}`)) as [number, number, number];
      const flex = [1, 2, 3].map((k) => axis(`${side}${f}${k}`, 'flex')) as FingerRig['flex'];
      const b1 = o(`${f}2`).clone();
      const b2 = o(`${f}3`).clone();
      // The skeleton ends at the last joint. A fingertip is a little shorter than the bone before it.
      const b3 = axis(`${side}${f}3`, 'bone').multiplyScalar(b2.length() * (f === 'Thumb' ? 0.9 : 0.95));
      return { joints, root: o(`${f}1`).clone(), bones: [b1, b2, b3], flex, side: new Vector3().crossVectors(axis(`${side}${f}1`, 'bone'), flex[0]).normalize(), radius: (f === 'Thumb' ? 0.0095 : f === 'Pinky' ? 0.0068 : 0.0078) * this.scale };
    });
    return {
      side, sign: signOf(side), shoulder: j('Shoulder'), upper: j('UpperArm'), fore: j('Forearm'), hand: j('Hand'),
      upperLength: o('Forearm').length(), foreLength: o('Hand').length(),
      upperRest: this.rest(`${side}UpperArm`, o('Forearm')), foreRest: this.rest(`${side}Forearm`, o('Hand')),
      handRest: frame(new Quaternion(), fingers, palm).invert(), fingers, palm, thumbward,
      palmPoint: knuckle.clone().multiplyScalar(0.62).addScaledVector(palm, 0.017 * this.scale), knuckle, digits,
    };
  }

  private leg(side: Side, at: Vector3[]): LegRig {
    const j = (n: string): number => jointIndex(side + n);
    const o = (n: string): Vector3 => this.offsets[j(n)]!;
    const toeJoint = o('Toes').clone();
    const ball = toeJoint.clone();
    ball.y -= at[j('Toes')]!.y;
    const back = toeJoint.clone().setY(0).normalize().multiplyScalar(-0.052 * this.scale);
    return {
      side, sign: signOf(side), thigh: j('Thigh'), calf: j('Calf'), foot: j('Foot'), toes: j('Toes'),
      thighLength: o('Calf').length(), calfLength: o('Foot').length(),
      thighRest: this.rest(`${side}Thigh`, o('Calf')), calfRest: this.rest(`${side}Calf`, o('Foot')),
      toeJoint, ball, heel: back.setY(-at[j('Foot')]!.y),
    };
  }
}

/** World rotations and positions of all joints, plus local finger rotations. */
export class Pose {
  readonly q = JOINTS.map(() => new Quaternion());
  readonly p = JOINTS.map(() => new Vector3());
  /** Local rotations. Filled for fingers by the hand solver and for the rest by `localise`. */
  readonly local = JOINTS.map(() => new Quaternion());

  /** Position of a joint from its parent. */
  place(rig: Rig, j: number): Vector3 {
    const parent = PARENTS[j]!;
    return this.p[j]!.copy(rig.offsets[j]!).applyQuaternion(this.q[parent]!).add(this.p[parent]!);
  }
}

export { fromAxes };
