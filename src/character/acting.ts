/**
 * What people do on top of moving: aim, reload, call it in, get hit, hold on, hold each other. Each frame this fills the
 * tasks of the two hands and the bias of the trunk in `Motion`; the legs and everything else stay with the movement.
 */
import type { BodyPart, Gesture, HoldSnapshot, RunnerSnapshot, StrikeKind, UnitSnapshot } from '../sim/pursuit/contract';
import type { V3 } from '../sim/vec';
import { FIST, LOOSE, mixShape, OPEN, PISTOL, type Shape, SUPPORT } from './hand';
import { clamp01, curve, DEG, drift, ease, Follow1, frame, mix, Quaternion, ramp, reject, smooth, Vector3, Y } from './math';
import type { HandTask, Motion } from './motion';
import type { Side } from './rig';

/** A pointing index finger, the others folded. */
const POINT: Shape = (() => {
  const s = FIST.slice();
  s.set([4, 6, 4], 3);
  return s;
})();

/** Position from the middle of the shoulders in metres: right, up, forward. Directions in the same axes. */
interface Hold {
  at: [number, number, number];
  fingers: [number, number, number];
  palm: [number, number, number];
  shape: Shape;
  /** Elbow direction. */
  elbow?: [number, number, number];
}

const a = new Vector3();
const b = new Vector3();
const c = new Vector3();
const forward = new Vector3();
const right = new Vector3();
const up = new Vector3();
const q = new Quaternion();

const STRIKE_TIME: Partial<Record<StrikeKind, number>> = { shove: 0.42, disarm: 0.7, shoulder: 0.45, baton: 0.5, tackle: 0.6 };

export class Acting {
  /** The view of the player or the gaze of a unit. */
  private readonly aim = new Vector3(0, 0, -1);
  private readonly raise = new Follow1();
  private readonly weights = { left: new Follow1(), right: new Follow1() };
  private gesture: Gesture = 'none';
  private progress = 0;
  private weapon: UnitSnapshot['weapon'] = 'none';
  private target: V3 | null = null;
  private wound: BodyPart | null = null;
  private clutch = 0;
  private push = 0;
  private recoil = 0;
  private time = 0;
  private alert = 0;
  private winded = new Follow1();
  private strikeKind: StrikeKind | null = null;
  private strikeAt: V3 = { x: 0, y: 0, z: 0 };
  private strikeT = 1;
  private holds: readonly HoldSnapshot[] = [];
  private reload = 0;
  private hurt = 0;
  private armed = false;
  private readonly offset = { yaw: 0, pitch: 0 };
  private mine = false;
  private rising = 0;

  constructor(private readonly motion: Motion) {
    motion.work = (side, shoulder, task) => this.hand(side, shoulder, task);
  }

  /** Something hits or shoves this body. `impulse` in m/s, world space. */
  jolt(part: BodyPart | null, impulse: V3): void {
    this.motion.jolt(part, impulse);
    if (part && part !== 'head') {
      this.wound = part;
      this.clutch = 1;
    }
  }

  fire(): void {
    this.recoil = 1;
  }

  /** A blow of the player's own, aimed at a point in the world. Kicks belong to the legs and are aimed there. */
  strike(kind: StrikeKind, at: V3): void {
    if (kind === 'wall-kick' || kind === 'vault-kick' || kind === 'stomp' || kind === 'slide') {
      this.motion.kick(at);
      return;
    }
    this.strikeKind = kind;
    this.strikeAt = { ...at };
    this.strikeT = 0;
  }

  /** The player: gun, holds and wounds. */
  runner(s: RunnerSnapshot, viewYaw: number, viewPitch: number, dt: number): void {
    this.mine = true;
    this.armed = s.gun !== null;
    this.weapon = s.gun ? 'handgun' : 'none';
    this.gesture = s.gun && s.gun.reload > 0 ? 'reload' : s.gun && s.gun.raised > 0.02 ? 'aim' : 'none';
    this.reload = s.gun?.reload ?? 0;
    this.raise.to(s.gun?.raised ?? 0, 24, dt);
    this.offset.yaw = s.aimOffset.yaw;
    this.offset.pitch = s.aimOffset.pitch;
    this.direct(viewYaw + s.aimOffset.yaw, viewPitch + s.aimOffset.pitch);
    this.holds = s.holds;
    this.hurt = ramp(1 - s.health, 0.55, 0.9);
    this.motion.bias.lean = 7 * this.hurt;
  }

  /** Anybody else. */
  unit(u: UnitSnapshot, dt: number): void {
    if (u.gesture !== this.gesture && u.gesture === 'fire') this.fire();
    this.gesture = u.gesture;
    this.progress = u.gestureTime;
    this.weapon = u.weapon;
    this.armed = u.weapon !== 'none';
    this.target = u.target;
    this.alert = u.alert;
    this.wound = u.wound ?? this.wound;
    const { eye } = u.body;
    const to = u.target ?? u.gaze;
    this.aim.set(to.x - eye.x, to.y - eye.y, to.z - eye.z);
    if (this.aim.lengthSq() < 1e-4) this.direct(u.body.yaw, 0);
    this.aim.normalize();
    const hit = Math.hypot(u.impulse.x, u.impulse.y, u.impulse.z);
    // The impulse arrives at once and decays; only its arrival is a blow.
    if (hit > this.push + 0.6) this.jolt(u.wound, u.impulse);
    this.push = hit;
    const aiming = u.gesture === 'aim' || u.gesture === 'fire' || (u.gesture === 'reload' && this.raise.x > 0.3);
    this.raise.to(aiming ? 1 : 0, aiming ? 9 : 7, dt);

    const { bias } = this.motion;
    const still = 1 - clamp01(Math.hypot(u.body.velocity.x, u.body.velocity.z) / 1.4);
    const tired = this.winded.to(Math.max(u.gesture === 'winded' ? 1 : 0, u.intent === 'rest' ? 0.8 : 0) * still, 3.5, dt);
    const kneels = (u.gesture === 'kneel' || u.gesture === 'surrender') ? still : 0;
    const limps = u.gesture === 'limp' || u.wound === 'leftLeg' || u.wound === 'rightLeg';
    bias.lean = 44 * tired + (u.gesture === 'duck' ? 38 : 0) + (u.gesture === 'tackle' ? 46 * smooth(u.gestureTime * 3) : 0) + (u.gesture === 'swing' ? 14 * Math.sin(Math.PI * u.gestureTime) : 0) + (limps ? 7 : 0) - (aiming ? -5 : 0);
    bias.side = limps ? (u.wound === 'leftLeg' ? -1 : 1) * 7 * Math.max(0, Math.cos(2 * Math.PI * (u.body.phase - (u.wound === 'leftLeg' ? 0 : 0.5)))) : 0;
    bias.direct = u.ragdoll !== null;
    bias.sink = 0.49 * kneels + (u.gesture === 'duck' ? 0.22 : 0) + 0.06 * tired;
    bias.kneel = kneels;
    // Up from the ground: hands and feet under the body first, then the legs.
    const rising = u.ragdoll ? u.ragdoll.weight : 0;
    this.rising = rising < 1 ? ramp(rising, 0.02, 0.5) : 0;
    if (u.ragdoll) {
      const crouch = ramp(rising, 0, 0.62);
      bias.sink = 0.5 * crouch;
      bias.lean = 52 * crouch;
    }
    bias.twist = aiming && this.weapon === 'rifle' ? -32 : u.gesture === 'swing' ? 40 * curve([[0, 0], [0.35, -1], [0.6, 0.8], [1, 0]], u.gestureTime) : aiming ? -8 : 0;
  }

  /** Once per pose, after `runner` or `unit` if there is one. */
  step(dt: number): void {
    this.time += dt;
    this.recoil *= Math.exp(-dt * 13);
    this.clutch = Math.max(0, this.clutch - dt / 2.6);
    if (this.strikeT < 1 && this.strikeKind) this.strikeT = Math.min(1, this.strikeT + dt / (STRIKE_TIME[this.strikeKind] ?? 0.4));
    if (this.strikeT >= 1) this.strikeKind = null;
    this.dt = dt;
  }
  private dt = 0;

  private direct(yaw: number, pitch: number): void {
    this.aim.set(-Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), -Math.cos(yaw) * Math.cos(pitch));
  }

  // Hands --------------------------------------------------------------------------------------------------------

  private hand(side: Side, shoulder: Vector3, task: HandTask): void {
    const sign = side === 'left' ? -1 : 1;
    const { motion } = this;
    const { chest, neck, eye, thigh, level } = motion.landmarks(side);
    const now = this.dt;
    let want = 0;
    let quick = 12;

    if (this.strikeKind && this.strikeT < 1) {
      want = this.blow(side, sign, shoulder, task, neck);
      quick = 40;
    } else if (this.gesture === 'reload' && this.weapon === 'handgun') want = this.loading(side, sign, task, eye, neck, thigh);
    else if (this.weapon === 'handgun' && this.raise.x > 0.03) want = this.aimHandgun(side, sign, task, eye, neck);
    else if (this.weapon === 'rifle' || this.weapon === 'foam') want = this.shoulderArm(side, sign, task, neck, level);
    else {
      if (this.winded.x > 0.05) {
        // Leaning on the knees to breathe.
        forward.set(0, 0, -1).applyQuaternion(level);
        right.set(1, 0, 0).applyQuaternion(level);
        this.orient(task, c.copy(right).multiplyScalar(-sign * 0.45).addScaledVector(forward, 0.7).addScaledVector(Y, -0.55).normalize(), b.copy(forward).multiplyScalar(-0.6).addScaledVector(Y, -1));
        task.wrist.copy(motion.kneeOf(side)).addScaledVector(forward, 0.02).addScaledVector(Y, 0.1).addScaledVector(c, -0.07);
        mixShape(task.shape, LOOSE, OPEN, 0.5);
        this.bendElbow(task, task.wrist, neck, sign, 0.3);
        task.weight = this.weights[side].to(smooth(this.winded.x * 1.4), 12, now);
        return;
      }
      const hold = this.pose(side, sign);
      if (hold) {
        this.fill(task, hold, sign, chest, neck, side);
        want = this.strength(side);
      }
    }
    // Hands on somebody, or somebody's hands on this body.
    if (want === 0 && this.target && (this.gesture === 'reach' || this.gesture === 'hold' || this.gesture === 'tackle')) {
      a.set(this.target.x, this.target.y, this.target.z).addScaledVector(right.crossVectors(b.copy(this.target as Vector3).sub(neck).setY(0).normalize(), Y), sign * 0.16);
      this.towards(task, a, shoulder, sign, this.gesture === 'hold' ? FIST : OPEN);
      want = this.gesture === 'reach' ? 0.9 * smooth(this.progress * 4) : 1;
      quick = 18;
    }
    const held = this.holds[0];
    if (want === 0 && held && (side === 'left' || !this.armed)) {
      // Tears at the hand or the hook that holds on, harder the longer it lasts.
      const shake = 0.03 * Math.sin(this.time * 31 + sign) * (0.4 + held.secured);
      a.set(held.at.x + shake, held.at.y + 0.02 * sign + shake, held.at.z);
      this.towards(task, a, shoulder, sign, FIST);
      want = 0.85 * clamp01(held.grip * 1.5);
      quick = 16;
    }
    if (this.rising > 0) {
      // Pushes off the ground on both hands, for as long as they reach it.
      const { p } = motion.pose;
      forward.set(0, 0, -1).applyQuaternion(level);
      right.set(1, 0, 0).applyQuaternion(level);
      const ground = Math.min(p[motion.rig.legs.left.toes]!.y, p[motion.rig.legs.right.toes]!.y) - 0.03;
      task.wrist.copy(neck).addScaledVector(forward, 0.12).addScaledVector(right, sign * 0.2).setY(ground + 0.075);
      this.orient(task, c.copy(forward).addScaledVector(right, sign * 0.4).normalize(), b.set(0, -1, 0));
      task.shape.set(OPEN);
      this.bendElbow(task, task.wrist, neck, sign, 0.2);
      task.weight = smooth(this.rising * 1.3);
      this.weights[side].reset();
      return;
    }
    if (want === 0) want = this.wounded(side, sign, task, chest, thigh);
    if (want === 0 && this.weapon !== 'none' && side === 'right') mixShape(motion.arms.right.shape, motion.arms.right.shape, this.weapon === 'baton' ? FIST : PISTOL, 1);
    task.weight = this.weights[side].to(want, quick, now);
    if (task.weight < 0.004) task.weight = 0;
  }

  /** Both arms out in front, sights at eye height. The barrel follows the aim, not the head. */
  private aimHandgun(side: Side, sign: -1 | 1, task: HandTask, eye: Vector3, neck: Vector3): number {
    const k = smooth(this.raise.x);
    forward.copy(this.aim);
    right.crossVectors(forward, Y).normalize();
    up.crossVectors(right, forward);
    // Comes up from a compressed ready in front of the chest.
    const out = mix(0.3, this.mine ? 0.5 : 0.54, k) - 0.05 * this.recoil;
    const down = mix(0.24, 0.078, k);
    a.copy(eye).addScaledVector(forward, out).addScaledVector(up, -down);
    a.addScaledVector(up, 0.004 * Math.sin(this.time * 2.1));
    const kick = this.recoil * 9 * DEG;
    c.copy(forward).multiplyScalar(Math.cos(kick)).addScaledVector(up, Math.sin(kick) - 0.25 * (1 - k));
    c.normalize();
    if (side === 'right') {
      task.shape.set(PISTOL);
      if (this.recoil > 0.5) task.shape.set([22, 38, 22], 3);
      this.orient(task, c, b.copy(right).negate());
      // The wrist sits behind and under the line of the barrel.
      task.wrist.copy(a).addScaledVector(c, -0.11).addScaledVector(up, -0.045).addScaledVector(right, 0.012);
    } else {
      task.shape.set(SUPPORT);
      b.copy(c).addScaledVector(right, 0.35).addScaledVector(up, -0.18).normalize();
      this.orient(task, b, a.copy(right).addScaledVector(forward, -0.2));
      a.copy(eye).addScaledVector(forward, out).addScaledVector(up, -down);
      task.wrist.copy(a).addScaledVector(c, -0.075).addScaledVector(up, -0.078).addScaledVector(right, -0.062);
    }
    this.bendElbow(task, task.wrist, neck, sign, 0.8);
    return clamp01(this.raise.x * 4);
  }

  /** Magazine out, a new one from the belt, slide released. `reload` runs from 0 to 1. */
  private loading(side: Side, sign: -1 | 1, task: HandTask, eye: Vector3, neck: Vector3, thigh: Vector3): number {
    const t = this.mine ? this.reload : this.progress;
    forward.copy(this.aim).setY(this.aim.y * 0.4).normalize();
    right.crossVectors(forward, Y).normalize();
    up.crossVectors(right, forward);
    a.copy(eye).addScaledVector(forward, 0.37).addScaledVector(up, -0.2).addScaledVector(right, 0.05);
    const tilt = smooth(t / 0.15) * (1 - ramp(t, 0.82, 1));
    if (side === 'right') {
      task.shape.set(PISTOL);
      c.copy(forward).addScaledVector(up, 0.5 * tilt).addScaledVector(right, -0.25 * tilt).normalize();
      this.orient(task, c, b.copy(right).negate().addScaledVector(up, 0.55 * tilt));
      task.wrist.copy(a).addScaledVector(c, -0.1).addScaledVector(up, -0.05 + 0.012 * Math.exp(-(((t - 0.6) / 0.03) ** 2)));
    } else {
      const well = a.clone().addScaledVector(up, -0.12).addScaledVector(right, -0.03);
      const belt = thigh.clone().addScaledVector(up, 0.1).addScaledVector(right, -0.1).addScaledVector(forward, 0.05);
      const slide = a.clone().addScaledVector(up, 0.05).addScaledVector(right, -0.05);
      const go = ease(t / 0.26);
      const back = ease((t - 0.3) / 0.27);
      const over = ease((t - 0.62) / 0.12);
      task.wrist.copy(a).addScaledVector(up, -0.08).addScaledVector(right, -0.06).lerp(belt, go).lerp(well.addScaledVector(up, -0.06 * (1 - ease((t - 0.52) / 0.08))), back).lerp(slide.addScaledVector(forward, -0.07 * ramp(t, 0.76, 0.82)), over);
      mixShape(task.shape, FIST, LOOSE, 0.45);
      this.orient(task, c.copy(up).multiplyScalar(0.8).addScaledVector(forward, 0.4).addScaledVector(right, 0.35).normalize(), b.copy(right).addScaledVector(forward, 0.2 - over));
    }
    this.bendElbow(task, task.wrist, neck, sign, 0.7);
    return 1;
  }

  /** Two hands on something long: at the shoulder to shoot, across the body to carry. */
  private shoulderArm(side: Side, sign: -1 | 1, task: HandTask, neck: Vector3, level: Quaternion): number {
    const k = smooth(this.raise.x);
    b.set(0, 0, -1).applyQuaternion(level);
    right.crossVectors(b, Y).normalize();
    // Carried: muzzle down to the left.
    c.copy(b).multiplyScalar(0.55).addScaledVector(right, -0.75).addScaledVector(Y, -0.42).normalize();
    forward.copy(c).lerp(this.aim, k).normalize();
    right.crossVectors(forward, Y).normalize();
    up.crossVectors(right, forward);
    const chestRight = c.set(1, 0, 0).applyQuaternion(level);
    const butt = a.copy(neck).addScaledVector(chestRight, mix(0.12, 0.13, k)).addScaledVector(Y, mix(-0.2, -0.02, k)).addScaledVector(b, mix(0.15, 0.09, k));
    const along = side === 'right' ? 0.2 : this.weapon === 'foam' ? 0.42 : 0.5;
    const grip = butt.addScaledVector(forward, along - 0.03 * this.recoil);
    if (side === 'right') {
      task.shape.set(PISTOL);
      this.orient(task, c.copy(forward).addScaledVector(up, -0.25).normalize(), b.copy(right).negate());
      task.wrist.copy(grip).addScaledVector(up, -0.075).addScaledVector(forward, -0.07);
    } else {
      mixShape(task.shape, LOOSE, FIST, 0.4);
      this.orient(task, c.copy(forward).multiplyScalar(0.55).addScaledVector(right, 0.75).addScaledVector(up, 0.25).normalize(), b.copy(up).addScaledVector(right, 0.25));
      task.wrist.copy(grip).addScaledVector(up, -0.05).addScaledVector(c, -0.075);
    }
    this.bendElbow(task, task.wrist, neck, sign, mix(0.7, 0.9, k));
    return 1;
  }

  /** Hand shapes of the calm gestures, from the middle of the shoulders. */
  private pose(side: Side, sign: -1 | 1): Hold | null {
    const s = sign;
    const beat = drift(this.time * 0.9, 3 + s);
    switch (this.gesture) {
      case 'radio': // presses the key of the microphone clipped to the left shoulder
        return side === 'left' ? { at: [-0.13 + 0.004 * beat, -0.02, 0.16], fingers: [0.45, 0.8, -0.35], palm: [0.25, 0.2, -1], shape: FIST, elbow: [-0.6, -1, 0.2] } : null;
      case 'listen':
        return side === 'left' ? { at: [-0.14, 0.13, 0.09], fingers: [0.15, 0.85, -0.45], palm: [1, 0, -0.2], shape: LOOSE, elbow: [-1, -0.6, 0.2] } : null;
      case 'point':
        return side === 'right' ? { at: [0.16, 0.02, 0.5], fingers: [0, 0.03, 1], palm: [-0.7, -0.7, 0], shape: POINT, elbow: [0.6, -1, 0] } : null;
      case 'surrender':
        return { at: [s * (0.3 + 0.008 * beat), 0.2, 0.1], fingers: [s * 0.12, 1, -0.05], palm: [0, 0.1, 1], shape: OPEN, elbow: [s, -0.8, 0] };
      case 'refuse':
        return { at: [s * 0.24, -0.16 + 0.015 * beat, 0.34], fingers: [s * 0.45, 0.6, 0.6], palm: [0, -0.35, 1], shape: OPEN, elbow: [s, -1, -0.3] };
      case 'duck':
        return { at: [s * 0.1, 0.26, 0.05], fingers: [-s * 0.7, 0.5, -0.5], palm: [-s * 0.3, -1, -0.2], shape: LOOSE, elbow: [s, -0.1, 0.6] };
      case 'swing': {
        if (side === 'left') return { at: [-0.2, -0.14, 0.3], fingers: [0.4, 0.5, 0.7], palm: [0.4, -0.6, 0.6], shape: OPEN, elbow: [-1, -1, 0] };
        // Wound up behind the shoulder, then across and down.
        const x = curve([[0, 0.3], [0.35, 0.42], [0.55, 0.1], [0.72, -0.22], [1, 0.1]], this.progress);
        const y = curve([[0, -0.1], [0.35, 0.34], [0.55, 0.12], [0.72, -0.3], [1, -0.3]], this.progress);
        const z = curve([[0, 0.25], [0.35, -0.12], [0.55, 0.52], [0.72, 0.36], [1, 0.25]], this.progress);
        const tip = curve([[0, 0.6], [0.35, 1], [0.55, 0.1], [0.72, -0.5], [1, 0.4]], this.progress);
        return { at: [x, y, z], fingers: [-0.3, tip * 0.5, 0.9], palm: [-1, -0.2, 0], shape: FIST, elbow: [1, -0.7, -0.4] };
      }
      case 'stagger':
        return { at: [s * 0.46, -0.08 + 0.09 * Math.sin(this.time * 11 + s * 1.3), 0.18], fingers: [s * 0.8, 0.1, 0.6], palm: [0, -1, 0.1], shape: OPEN, elbow: [s * 0.4, -0.4, -1] };
      default:
        return null;
    }
  }

  private strength(side: Side): number {
    const t = this.progress;
    if (this.gesture === 'swing') return side === 'right' ? 1 : 0.8;
    return Math.min(smooth(t * 5 + 0.15), smooth((1.02 - t) * 7));
  }

  /** Shove, grab for a weapon, drop a shoulder. */
  private blow(side: Side, sign: -1 | 1, shoulder: Vector3, task: HandTask, neck: Vector3): number {
    const t = this.strikeT;
    a.set(this.strikeAt.x, this.strikeAt.y, this.strikeAt.z);
    forward.copy(a).sub(neck).setY(0).normalize();
    right.crossVectors(forward, Y);
    if (this.strikeKind === 'disarm') {
      // Both hands close on the weapon, turn it out of the grip and bring it in.
      const pull = ease((t - 0.42) / 0.34);
      b.copy(neck).addScaledVector(forward, 0.32).addScaledVector(Y, -0.26);
      a.lerp(b, pull).addScaledVector(right, sign * mix(0.05, 0.03, pull)).addScaledVector(Y, side === 'right' ? 0.02 : -0.03);
      this.towards(task, a, shoulder, sign, FIST);
      task.q.premultiply(q.setFromAxisAngle(forward, -1.1 * Math.sin(Math.PI * clamp01((t - 0.36) / 0.34))));
      return Math.min(smooth(t / 0.18), smooth((1 - t) / 0.2));
    }
    if (this.strikeKind === 'shoulder') {
      // The arm is pulled in tight on the side that goes in first.
      if (side === 'left') return 0;
      b.copy(neck).addScaledVector(right, 0.06).addScaledVector(Y, -0.2).addScaledVector(forward, 0.16);
      this.towards(task, b, shoulder, sign, FIST);
      return Math.min(smooth(t / 0.2), smooth((1 - t) / 0.35));
    }
    a.addScaledVector(right, sign * 0.13);
    this.towards(task, a, shoulder, sign, OPEN);
    return Math.min(ease(t / 0.3), smooth((1 - t) / 0.45));
  }

  /** One hand goes to where it hurts. */
  private wounded(side: Side, sign: -1 | 1, task: HandTask, chest: Quaternion, thigh: Vector3): number {
    const part = this.mine ? (this.hurt > 0.05 ? 'belly' : this.clutch > 0 ? this.wound : null) : this.clutch > 0 ? this.wound : null;
    if (!part) return 0;
    const helper: Side = part === 'leftArm' ? 'right' : part === 'rightArm' ? 'left' : part === 'rightLeg' ? 'right' : 'left';
    if (side !== helper || (side === 'right' && this.armed)) return 0;
    forward.set(0, 0, -1).applyQuaternion(chest);
    right.set(1, 0, 0).applyQuaternion(chest);
    up.set(0, 1, 0).applyQuaternion(chest);
    if (part === 'leftArm' || part === 'rightArm') a.copy(this.motion.elbowOf(part === 'leftArm' ? 'left' : 'right')).addScaledVector(up, 0.07).addScaledVector(forward, 0.04);
    else if (part === 'leftLeg' || part === 'rightLeg') a.copy(thigh).addScaledVector(up, -0.12).addScaledVector(forward, 0.11);
    else a.copy(thigh).addScaledVector(up, part === 'chest' ? 0.36 : 0.17).addScaledVector(forward, 0.13).addScaledVector(right, -sign * 0.02);
    // The palm lies on the place, fingers towards the other side.
    c.copy(right).multiplyScalar(-sign).addScaledVector(up, -0.25).normalize();
    this.orient(task, c, b.copy(forward).negate());
    task.wrist.copy(a).addScaledVector(c, -0.06);
    mixShape(task.shape, LOOSE, OPEN, 0.3);
    this.bendElbow(task, task.wrist, this.motion.landmarks(side).neck, sign, 0.4);
    return this.mine ? Math.max(0.75 * this.hurt, smooth(this.clutch * 2)) : smooth(this.clutch * 2);
  }

  // Helpers ------------------------------------------------------------------------------------------------------

  /** The palm meets a point coming from the shoulder. */
  private towards(task: HandTask, at: Vector3, shoulder: Vector3, sign: -1 | 1, shape: Shape): void {
    c.copy(at).sub(shoulder).normalize();
    b.crossVectors(c, Y).normalize(); // to the right of the way there
    task.shape.set(shape);
    if (shape === OPEN) this.orient(task, up.set(0, 0.9, 0).addScaledVector(b, -sign * 0.1).addScaledVector(c, 0.35).normalize(), right.copy(c));
    else this.orient(task, up.copy(c).addScaledVector(Y, 0.1).normalize(), right.copy(b).multiplyScalar(-sign).addScaledVector(Y, -0.6));
    task.wrist.copy(at).addScaledVector(c, shape === OPEN ? -0.045 : -0.08).addScaledVector(Y, shape === OPEN ? -0.05 : 0);
    this.bendElbow(task, task.wrist, shoulder, sign, 0.8);
  }

  private fill(task: HandTask, h: Hold, sign: -1 | 1, chest: Quaternion, neck: Vector3, side: Side): void {
    const world = (v: [number, number, number], out: Vector3): Vector3 => out.set(v[0], v[1], -v[2]).applyQuaternion(chest);
    task.shape.set(h.shape);
    task.wrist.copy(neck).add(world(h.at, a));
    // Pointing goes where the eyes are, wherever the chest is turned.
    if (this.gesture === 'point' && side === 'right') {
      task.wrist.copy(neck).addScaledVector(this.aim, 0.56).addScaledVector(world([1, 0, 0], a), 0.13);
      this.orient(task, c.copy(this.aim), world(h.palm, b));
    } else this.orient(task, world(h.fingers, c).normalize(), world(h.palm, b));
    const e = h.elbow ?? [sign, -1, 0];
    this.setHinge(task, world([e[0], e[1], e[2]], a), neck);
  }

  private orient(task: HandTask, fingers: Vector3, palm: Vector3): void {
    const { handRest } = this.motion.arms[this.current(task)].rig;
    frame(task.q, fingers, palm).multiply(handRest);
  }
  private current(task: HandTask): Side {
    return task === this.motion.arms.left.task ? 'left' : 'right';
  }

  /** Elbow down and out by `drop`: 1 straight down, 0 out to the side. */
  private bendElbow(task: HandTask, wrist: Vector3, root: Vector3, sign: -1 | 1, drop: number): void {
    const axis = new Vector3().copy(wrist).sub(root).normalize();
    const side = new Vector3().crossVectors(axis, Y).normalize().multiplyScalar(sign * (1 - drop));
    side.y -= drop;
    this.setHinge(task, side, root);
  }
  private setHinge(task: HandTask, elbow: Vector3, root: Vector3): void {
    const axis = new Vector3().copy(task.wrist).sub(root).normalize();
    reject(elbow, axis);
    task.hinge.crossVectors(elbow, axis);
    if (task.hinge.lengthSq() < 1e-6) task.hinge.set(1, 0, 0);
    task.hinge.normalize();
  }
}
