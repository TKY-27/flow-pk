/** Coded test poses that expose deformation defects. Animation proper belongs to the animation specialist. */
import * as THREE from 'three/webgpu';
import type { Character } from '../character/assets/cast';

export type Side = 'left' | 'right';
const DEG = Math.PI / 180;
const FINGERS = ['Index', 'Middle', 'Ring', 'Pinky'] as const;

const a = new THREE.Quaternion();
const b = new THREE.Quaternion();
const c = new THREE.Quaternion();
const side3 = new THREE.Vector3();

/** Turns a joint from rest by degrees: `flex` bends it, `side` spreads it, `twist` rolls it about its own bone. */
export function turn(who: Character, joint: string, flex = 0, side = 0, twist = 0): void {
  const { bone, flex: axis } = who.axes(joint);
  side3.crossVectors(bone, axis).normalize();
  a.setFromAxisAngle(axis, flex * DEG);
  b.setFromAxisAngle(side3, side * DEG);
  c.setFromAxisAngle(bone, twist * DEG);
  who.joint(joint).quaternion.copy(a.multiply(b).multiply(c));
}

export interface HandShape {
  /** Knuckle, middle and end joint flexion of the four fingers, degrees. */
  curl: [number, number, number];
  /** Extra flexion per finger from index to little finger. */
  lean?: number;
  spread?: number;
  thumb: [flex: number, side: number, twist: number, middle: number, end: number];
}

/** The closed shapes come from pipeline/characters/solve_grips.py. */
export const HANDS = {
  rest: { curl: [18, 24, 12], lean: 4, spread: 0, thumb: [8, 0, 0, 12, 14] },
  flat: { curl: [-8, 2, 0], spread: 5, thumb: [-6, 6, 0, 0, -4] },
  /** Fingertips and last pads over an edge. */
  ledge: { curl: [26, 51, 26], lean: -3, spread: 1, thumb: [4, 4, 0, 10, 10] },
  /** Around a 4 cm bar. */
  bar: { curl: [51, 85, 49], lean: -4, spread: 0, thumb: [22, -6, 0, 24, 11] },
  fist: { curl: [73, 103, 67], lean: -1, spread: 0, thumb: [19, -8, -2, 41, 38] },
  pistol: { curl: [49, 83, 48], lean: -4, spread: 0, thumb: [25, -6, 0, 21, 9] },
} satisfies Record<string, HandShape>;

export function shapeHand(who: Character, side: Side, h: HandShape): void {
  FINGERS.forEach((f, i) => {
    const extra = (h.lean ?? 0) * i;
    turn(who, `${side}${f}1`, h.curl[0] + extra, (h.spread ?? 0) * (1.5 - i) * (side === 'left' ? 1 : -1));
    turn(who, `${side}${f}2`, h.curl[1] + extra);
    turn(who, `${side}${f}3`, h.curl[2]);
  });
  const [flex, across, twist, middle, end] = h.thumb;
  turn(who, `${side}Thumb1`, flex, side === 'left' ? across : -across, twist);
  turn(who, `${side}Thumb2`, middle);
  turn(who, `${side}Thumb3`, end);
}

const p0 = new THREE.Vector3();
const p1 = new THREE.Vector3();
const p2 = new THREE.Vector3();
const want = new THREE.Vector3();
const pole = new THREE.Vector3();
const q0 = new THREE.Quaternion();
const q1 = new THREE.Quaternion();
const q2 = new THREE.Quaternion();

/** Sets a joint's local rotation so its model-space rotation becomes `q`. */
function setModelRotation(who: Character, joint: THREE.Object3D, q: THREE.Quaternion): void {
  joint.parent!.getWorldQuaternion(q0);
  who.group.getWorldQuaternion(q1);
  joint.quaternion.copy(q0.invert().multiply(q1).multiply(q));
  joint.updateMatrixWorld(true);
}

/**
 * Two-bone reach. `target` is the wrist or ankle position and `hint` the direction the elbow or knee points to, both in
 * the character's own space. `end` is the model-space rotation of the hand or foot from rest.
 */
export function reach(who: Character, limb: [string, string, string], target: THREE.Vector3, hint: THREE.Vector3, end: THREE.Quaternion): void {
  const [upper, lower, tip] = limb.map((n) => who.joint(n)) as [THREE.Object3D, THREE.Object3D, THREE.Object3D];
  who.group.updateMatrixWorld(true);
  who.group.worldToLocal(upper.getWorldPosition(p0));
  const l1 = lower.position.length();
  const l2 = tip.position.length();
  want.copy(target).sub(p0);
  const d = Math.min(want.length(), (l1 + l2) * 0.999);
  want.normalize();
  pole.copy(hint).addScaledVector(want, -hint.dot(want)).normalize();
  const cos = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d);
  const sin = Math.sqrt(Math.max(0, 1 - cos * cos));
  p1.copy(p0).addScaledVector(want, l1 * cos).addScaledVector(pole, l1 * sin); // elbow
  p2.copy(p0).addScaledVector(want, d);
  // Build each bone's rotation from two directions, so the flex axis stays the hinge and skin does not twist.
  const aim = (joint: THREE.Object3D, name: string, from: THREE.Vector3, to: THREE.Vector3): void => {
    const { flex } = who.axes(name);
    const restBone = joint === upper ? lower.position.clone().normalize() : tip.position.clone().normalize();
    const restHinge = flex.clone().addScaledVector(restBone, -flex.dot(restBone)).normalize();
    const bone = to.clone().sub(from).normalize();
    const hinge = new THREE.Vector3().crossVectors(p1.clone().sub(p0), p2.clone().sub(p1)).normalize();
    if (hinge.lengthSq() < 0.5) hinge.crossVectors(want, pole).normalize();
    hinge.addScaledVector(bone, -hinge.dot(bone)).normalize();
    const R = new THREE.Matrix4().makeBasis(bone, hinge, new THREE.Vector3().crossVectors(bone, hinge));
    const S = new THREE.Matrix4().makeBasis(restBone, restHinge, new THREE.Vector3().crossVectors(restBone, restHinge));
    setModelRotation(who, joint, q2.setFromRotationMatrix(R.multiply(S.transpose())));
  };
  aim(upper, limb[0], p0, p1);
  aim(lower, limb[1], p1, p2);
  setModelRotation(who, tip, end);
}

/** Rotation that takes the hand from rest so its fingers point along `fingers` and its palm faces `palm`. */
export function handRotation(who: Character, side: Side, fingers: THREE.Vector3, palm: THREE.Vector3): THREE.Quaternion {
  const { bone, flex } = who.axes(`${side}Hand`);
  // Curling about `flex` moves the fingertips towards the palm side.
  const restPalm = new THREE.Vector3().crossVectors(flex, bone).normalize();
  const basis = (x: THREE.Vector3, y: THREE.Vector3): THREE.Matrix4 => {
    const u = x.clone().normalize();
    const v = y.clone().addScaledVector(u, -y.dot(u)).normalize();
    return new THREE.Matrix4().makeBasis(u, v, new THREE.Vector3().crossVectors(u, v));
  };
  return new THREE.Quaternion().setFromRotationMatrix(basis(fingers, palm).multiply(basis(bone, restPalm).transpose()));
}

export function resetPose(who: Character): void {
  for (const j of who.joints.values()) j.quaternion.identity();
}
