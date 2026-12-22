/**
 * People who act. Where somebody walks, the controller of the game walks for them, recorded before the film starts, so
 * feet are planted by the same physics as in play. What the hands do is written here as keys: a place, the way the
 * fingers and the palm point, and the shape of the hand.
 */
import * as THREE from 'three/webgpu';
import type { Actor } from '../character/actor';
import { applyShape, LOOSE, mixShape, type Shape } from '../character/hand';
import { frame } from '../character/math';
import type { HandTask } from '../character/motion';
import { type ArmRig, Pose, type Side } from '../character/rig';
import type { Word } from '../character/face';
import type { CollisionWorld } from '../sim/collision';
import { DT, HEAD, type HeadProfile, type InputFrame, NO_INPUT, type PlayerSnapshot } from '../sim/contract';
import { interpolate, Player } from '../sim/player';
import { clamp, distH, sub, type V3, wrapAngle, yawOf } from '../sim/vec';
import type { Act } from './film';
import { along, type Keys } from './operator';

// Walking ----------------------------------------------------------------------------------------------------------------

/** A walk that has already happened: one snapshot per tick. */
export interface Recording {
  frames: readonly PlayerSnapshot[];
  /** The body at the end, for play to go on with. */
  last: Player;
}

export interface Start {
  at: V3;
  yaw: number;
  seed?: number;
  head?: HeadProfile;
}

export function record(world: CollisionWorld, start: Start, seconds: number, input: (t: number, player: Player) => InputFrame): Recording {
  const last = new Player(world, { head: HEAD.comfortable, ...start });
  const frames: PlayerSnapshot[] = [];
  for (let i = 0; i <= Math.ceil(seconds / DT); i++) {
    last.step(input(i * DT, last));
    frames.push(last.snapshot());
  }
  last.drain();
  return { frames, last };
}

export function moment(r: Recording, t: number): PlayerSnapshot {
  const x = clamp(t / DT, 0, r.frames.length - 1.001);
  const a = r.frames[Math.floor(x)]!;
  return interpolate(a, r.frames[Math.floor(x) + 1] ?? a, x % 1);
}

/** Look at something from `t` on, for as long as given. The head takes a third of a second to get there. */
export interface Look {
  t: number;
  for: number;
  at: V3 | ((eye: V3, yaw: number) => V3);
}

export interface Way {
  points: readonly V3[];
  /** Stick, 0..1, over the time of the recording. */
  pace: Keys;
  looks?: readonly Look[];
  /** Height over the ground ahead at which the eyes rest. */
  gaze?: number;
  /** Look here at the end of the way. */
  end?: V3;
}

/**
 * Walks along points the way people do: the eyes are ahead of the feet and turn into a corner before the body does.
 * On the last point it comes to a stop.
 */
export function follow(way: Way): (t: number, player: Player) => InputFrame {
  let next = 0;
  let yaw: number | null = null;
  let pitch = 0;
  let yawRate = 0;
  let pitchRate = 0;
  return (t, player) => {
    const { points } = way;
    const p = player.position;
    const { eye } = player;
    while (next < points.length - 1 && distH(p, points[next]!) < 0.38) next++;
    const target = points[next]!;
    const left = distH(p, target);
    const last = next === points.length - 1;
    // Two and a half metres ahead on the way, around the corner if there is one.
    let ahead = target;
    let far = 2.5 - left;
    for (let i = next + 1; far > 0 && i < points.length; i++) {
      const a = points[i - 1]!;
      const b = points[i]!;
      const d = distH(a, b);
      const s = Math.min(1, far / Math.max(0.01, d));
      ahead = { x: a.x + (b.x - a.x) * s, y: a.y + (b.y - a.y) * s, z: a.z + (b.z - a.z) * s };
      far -= d;
    }
    const look = way.looks?.find((l) => t >= l.t && t < l.t + l.for);
    const at = look ? (typeof look.at === 'function' ? look.at(eye, player.yaw) : look.at) : last && left < 1.2 && way.end ? way.end : { ...ahead, y: ahead.y + (way.gaze ?? 1.25) };
    const d = sub(at, eye);
    const flat = Math.hypot(d.x, d.z);
    yaw ??= player.yaw;
    const wantYaw = flat > 0.25 ? yawOf(d) : yaw;
    const wantPitch = clamp(Math.atan2(d.y, Math.max(0.1, flat)), -1.1, 0.8);
    // Head and eyes: quick for a look, slow for the way.
    const k = look ? 62 : 24;
    const c = 2 * Math.sqrt(k) * 0.94;
    yawRate += (clamp(wrapAngle(wantYaw - yaw), -1.2, 1.2) * k - yawRate * c) * DT;
    pitchRate += (clamp(wantPitch - pitch, -0.7, 0.7) * k - pitchRate * c) * DT;
    yaw += yawRate * DT;
    pitch += pitchRate * DT;
    let speed = along(way.pace, t);
    if (last) speed *= clamp((left - 0.04) / 0.55, 0, 1);
    const heading = yawOf(sub(target, p));
    const off = wrapAngle(heading - yaw);
    return { ...NO_INPUT, yaw, pitch, moveX: -Math.sin(off) * speed, moveY: Math.cos(off) * speed };
  };
}

/** Standing somewhere, as the controller stands there. */
export function standing(world: CollisionWorld, at: V3, yaw: number): PlayerSnapshot {
  return record(world, { at, yaw }, 0.6, () => ({ ...NO_INPUT, yaw })).frames.at(-1)!;
}

/** The same person on a seat: `drop` metres lower, feet on the floor in front. `floor` is where the feet are. */
export function seated(s: PlayerSnapshot, drop = 0.42, ahead = 0.52): PlayerSnapshot {
  const lower = (p: V3): V3 => ({ ...p, y: p.y - drop });
  const forward = (p: V3): V3 => ({ x: p.x - Math.sin(s.yaw) * ahead, y: p.y, z: p.z - Math.cos(s.yaw) * ahead });
  const { leftFoot, rightFoot } = s.contacts;
  return {
    ...s, com: lower(s.com), eye: lower(s.eye), head: { ...s.head, position: lower(s.head.position) }, cadence: 0, verb: 'stand', stature: 1,
    contacts: { ...s.contacts, leftFoot: { ...leftFoot, active: true, point: forward(leftFoot.point) }, rightFoot: { ...rightFoot, active: true, point: forward(rightFoot.point) } },
  };
}

// Hands ------------------------------------------------------------------------------------------------------------------

/** Right, up, forward. */
export type Local = readonly [number, number, number];
export interface Hold {
  /** Where the part of the hand named by `touch` is. */
  at: Local;
  fingers: Local;
  palm: Local;
  shape: Shape;
  /** Direction in which the elbow points. Left out: down and a little out. */
  elbow?: Local;
  /** Which part of the hand is at `at`: the middle of the palm, or the tip of a finger, thumb 0 to little finger 4. */
  touch?: 'palm' | 0 | 1 | 2 | 3 | 4;
  /**
   * What `at` and the directions are measured from. `body`: the ground under the person, turned with the chest.
   * `eyes`: the eyes, turned with the chest, level. `world`: runtime axes, x y z.
   */
  from?: 'body' | 'eyes' | 'world';
}
/** The hand arrives at `t` after moving for `take` seconds. `null` leaves it to the body. */
export interface HandKey {
  t: number;
  take?: number;
  to: Hold | null;
}

const probe = new Pose();
const bent = new THREE.Quaternion();
/** Tip of a finger in the space of the hand, for a shape of the hand. */
export function tip(arm: ArmRig, digit: number, shape: Shape, out: THREE.Vector3): THREE.Vector3 {
  applyShape(probe, arm, shape);
  const d = arm.digits[digit]!;
  out.copy(d.root);
  bent.identity();
  d.bones.forEach((bone, k) => {
    bent.multiply(probe.local[d.joints[k]!]!);
    out.add(new THREE.Vector3().copy(bone).applyQuaternion(bent));
  });
  return out;
}

interface Solved {
  wrist: THREE.Vector3;
  q: THREE.Quaternion;
  elbow: THREE.Vector3;
}
const Y = new THREE.Vector3(0, 1, 0);

function solve(h: Hold, arm: ArmRig, s: PlayerSnapshot, out: Solved): Solved {
  const from = h.from ?? 'body';
  const turn = new THREE.Quaternion();
  if (from !== 'world') turn.setFromAxisAngle(Y, s.yaw);
  const axes = (v: Local): THREE.Vector3 => (from === 'world' ? new THREE.Vector3(...v) : new THREE.Vector3(v[0], v[1], -v[2]).applyQuaternion(turn));
  const origin = from === 'world' ? new THREE.Vector3() : from === 'eyes' ? new THREE.Vector3(s.eye.x, s.eye.y, s.eye.z) : new THREE.Vector3(s.position.x, s.position.y, s.position.z);
  frame(out.q, axes(h.fingers).normalize(), axes(h.palm).normalize()).multiply(arm.handRest);
  const part = h.touch === undefined || h.touch === 'palm' ? new THREE.Vector3().copy(arm.palmPoint) : tip(arm, h.touch, h.shape, new THREE.Vector3());
  out.wrist.copy(origin).add(axes(h.at)).sub(part.applyQuaternion(out.q));
  out.elbow.copy(axes(h.elbow ?? [arm.sign * 0.45, -1, -0.1])).normalize();
  return out;
}

const solved = (): Solved => ({ wrist: new THREE.Vector3(), q: new THREE.Quaternion(), elbow: new THREE.Vector3() });
const a = solved();
const b = solved();
/** The way a hand covers a distance when nothing hurries it: least jerk. */
const reach = (x: number): number => (x <= 0 ? 0 : x >= 1 ? 1 : x * x * x * (10 - 15 * x + 6 * x * x));

function hand(keys: readonly HandKey[], t: number, arm: ArmRig, s: PlayerSnapshot, shoulder: THREE.Vector3, task: HandTask): void {
  let i = keys.findLastIndex((k) => k.t - (k.take ?? 0.45) <= t);
  if (i < 0) return;
  const now = keys[i]!;
  const before = keys[--i]?.to ?? null;
  const x = reach((t - now.t + (now.take ?? 0.45)) / (now.take ?? 0.45));
  if (!now.to && !before) return;
  if (now.to && before) {
    solve(before, arm, s, a);
    solve(now.to, arm, s, b);
    const way = a.wrist.distanceTo(b.wrist);
    a.wrist.lerp(b.wrist, x);
    // Hands travel in a shallow arc, never on a ruler.
    a.wrist.y += Math.sin(Math.PI * x) * Math.min(0.03, way * 0.08);
    a.q.slerp(b.q, x);
    a.elbow.lerp(b.elbow, x).normalize();
    mixShape(task.shape, before.shape, now.to.shape, x);
    task.weight = 1;
  } else {
    const only = (now.to ?? before)!;
    solve(only, arm, s, a);
    // Fingers open on the way and close at the end.
    mixShape(task.shape, LOOSE, only.shape, now.to ? reach(x * 1.6 - 0.6) : 1 - x);
    task.weight = now.to ? x : 1 - x;
  }
  task.wrist.copy(a.wrist);
  task.q.copy(a.q);
  const axis = b.wrist.copy(a.wrist).sub(shoulder).normalize();
  task.hinge.crossVectors(a.elbow, axis);
  if (task.hinge.lengthSq() < 1e-6) task.hinge.set(1, 0, 0);
  task.hinge.normalize();
}

// The person -------------------------------------------------------------------------------------------------------------

export interface Part {
  /** A walk, one snapshot to stay in, or a body somebody else works out. */
  body: Recording | PlayerSnapshot | ((t: number) => PlayerSnapshot);
  /** Time in the recording at which the shot begins. */
  from?: number;
  /** A point the eyes are on. */
  gaze?: (t: number) => V3 | null;
  left?: readonly HandKey[];
  right?: readonly HandKey[];
  /** Degrees forward, to the right and turned; metres lower. */
  lean?: Keys;
  side?: Keys;
  twist?: Keys;
  sink?: Keys;
  /** Lips, from `words` of a line. */
  says?: { t: number; words: readonly Word[] };
  /** The runner's own body, seen from inside. */
  show?: boolean;
  /** Play moves the body; only the hands act. */
  borrowed?: boolean;
  /** The camera looks out of this body's eyes. */
  eyes?: THREE.PerspectiveCamera;
  /** Things that follow the body, called after the pose. */
  with?: (t: number, person: Person) => void;
}

const DRESS = 1; // seconds a body is given to settle into its pose before the shot begins

export class Person implements Act {
  private time = 0;
  private spoken = false;
  private readonly rest: NonNullable<Actor['motion']['work']> | null;

  constructor(readonly actor: Actor, private readonly part: Part) {
    this.rest = actor.motion.work;
  }

  get object(): THREE.Object3D {
    return this.actor.group;
  }

  private body(t: number): PlayerSnapshot {
    const { body, from = 0 } = this.part;
    return typeof body === 'function' ? body(t) : 'frames' in body ? moment(body, from + t) : body;
  }

  reset(): void {
    const { actor, part } = this;
    const { motion } = actor;
    // One actor may play several parts, so the hook is hung up anew for every shot.
    motion.work = (side, shoulder, task) => {
      this.rest?.(side, shoulder, task);
      const keys = part[side];
      if (keys && actor.shown) hand(keys, this.time, motion.rig.arms[side], actor.shown, shoulder, task);
    };
    if (part.borrowed) return;
    actor.shown = null;
    actor.hush();
    this.spoken = false;
    for (let t = -DRESS; t < 0; t += 1 / 60) this.pose(t, 1 / 60, null);
  }

  update(t: number, dt: number, eye: V3): void {
    this.pose(t, dt, eye);
  }

  private pose(t: number, dt: number, eye: V3 | null): void {
    const { actor, part } = this;
    this.time = t;
    if (part.borrowed) return;
    const s = this.body(t);
    const { bias } = actor.motion;
    bias.lean = part.lean ? along(part.lean, t) : 0;
    bias.side = part.side ? along(part.side, t) : 0;
    bias.twist = part.twist ? along(part.twist, t) : 0;
    bias.sink = part.sink ? along(part.sink, t) : 0;
    if (part.says && t >= part.says.t && !this.spoken) {
      this.spoken = true;
      actor.speak(part.says.words, t - part.says.t);
    }
    if (part.show || part.eyes) {
      actor.show(s, dt);
      if (part.eyes) actor.camera(part.eyes);
    } else actor.bystander(s, dt, eye ?? s.eye, part.gaze?.(t) ?? null);
    part.with?.(t, this);
  }

  /** Takes the hands back to what play does with them. */
  leave(): void {
    this.actor.motion.work = this.rest;
  }

  /** Puts something into a hand. `at` and `turn` are in the space of the hand joint of a body of full size. */
  give(side: Side, object: THREE.Object3D, at: V3, turn = new THREE.Quaternion()): void {
    hang(this.actor, side, object, at, turn);
  }
}

/**
 * The turn of a thing in a hand, given which way its own axes +X and +Y point: `fingers`, `palm` (out of the palm) or
 * `thumb`, with a minus for the opposite.
 */
export function held(arm: ArmRig, x: Axis, y: Axis): THREE.Quaternion {
  const axis = (a: Axis): THREE.Vector3 => {
    const v = { fingers: arm.fingers, palm: arm.palm, thumb: arm.thumbward }[a.replace('-', '') as 'fingers' | 'palm' | 'thumb'];
    return new THREE.Vector3().copy(v).multiplyScalar(a.startsWith('-') ? -1 : 1);
  };
  const [ax, ay] = [axis(x), axis(y)];
  return new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(ax, ay, new THREE.Vector3().crossVectors(ax, ay)));
}
type Axis = 'fingers' | '-fingers' | 'palm' | '-palm' | 'thumb' | '-thumb';

/** The middle of a flat can lies this much further out of the palm than the grip was solved for, or finger tips come through it. */
export const inPalm = (arm: ArmRig, at: V3, out = 0.009): V3 => ({ x: at.x + arm.palm.x * out, y: at.y + arm.palm.y * out, z: at.z + arm.palm.z * out });

/** Hangs a thing on a hand joint, at its real size whatever the build of the body. */
export function hang(actor: Actor, side: Side, object: THREE.Object3D, at: V3, turn = new THREE.Quaternion()): void {
  const k = actor.motion.rig.scale;
  object.position.set(at.x / k, at.y / k, at.z / k);
  object.quaternion.copy(turn);
  object.scale.setScalar(1 / k);
  actor.character.joint(`${side}Hand`).add(object);
}

