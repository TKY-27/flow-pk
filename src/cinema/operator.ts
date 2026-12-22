/**
 * A person behind a camera. A shot says what the operator is asked to do: stand there, keep that in this part of the
 * picture, go wider now. What the picture shows is how somebody does it: they see an error late, start the pan with the
 * weight of the head, run a little past and come back, breathe, and stand on two feet.
 *
 * A take is worked out once, tick by tick, before the shot. Playing it only reads the result, so it is the same every
 * time and can be scrubbed.
 */
import { Rng } from '../core/rng';
import type { V3 } from '../sim/vec';

/** Values over seconds: [time, value]. Before the first and after the last key the value stands still. */
export type Keys = readonly (readonly [number, number])[];
export type Path = readonly (readonly [number, V3])[];

/** Monotone cubic through the keys: no overshoot, no kink, no stop at a key that lies on the way. */
export function along(keys: Keys, t: number): number {
  const n = keys.length;
  if (n === 0) throw new Error('A track needs at least one key');
  if (t <= keys[0]![0]) return keys[0]![1];
  if (t >= keys[n - 1]![0]) return keys[n - 1]![1];
  let i = 0;
  while (keys[i + 1]![0] < t) i++;
  const slope = (k: number): number => (k < 0 || k >= n - 1 ? 0 : (keys[k + 1]![1] - keys[k]![1]) / (keys[k + 1]![0] - keys[k]![0]));
  const tangent = (k: number): number => {
    const a = slope(k - 1);
    const b = slope(k);
    return a * b <= 0 ? 0 : (2 * a * b) / (a + b);
  };
  const [t0, v0] = keys[i]!;
  const [t1, v1] = keys[i + 1]!;
  const h = t1 - t0;
  const s = (t - t0) / h;
  return v0 * (1 + 2 * s) * (1 - s) ** 2 + tangent(i) * h * s * (1 - s) ** 2 + v1 * s * s * (3 - 2 * s) + tangent(i + 1) * h * s * s * (s - 1);
}

export function alongPath(path: Path, t: number): V3 {
  const axis = (k: 'x' | 'y' | 'z'): number => along(path.map(([at, p]) => [at, p[k]] as const), t);
  return { x: axis('x'), y: axis('y'), z: axis('z') };
}

/**
 * What carries the camera.
 * `sticks`: a fluid head on a tripod. `jib`: a short arm with a counterweight. `shoulder`: a person, standing or walking.
 */
export type Rig = 'sticks' | 'jib' | 'shoulder';

export interface Brief {
  rig: Rig;
  seconds: number;
  /** Where the camera is, or is carried to. World space. */
  place: V3 | Path;
  /** What the shot is about, world space. */
  subject: V3 | ((t: number) => V3);
  /** Where in the picture the subject belongs: −1..1 from left to right and from bottom to top. */
  frame?: { x?: number | Keys; y?: number | Keys };
  /** Focal length on a 36 mm wide negative. */
  lens: number | Keys;
  /** Metres to what is sharp. Left out: the distance to the subject. */
  focus?: number | Keys;
  /** Working aperture, f-number. */
  stop?: number;
  /** Stops over or under the meter. */
  exposure?: number | Keys;
  /** Degrees the operator leaves the horizon off. Nobody levels a shoulder. */
  tilt?: number;
  seed: number;
}

export interface Frame {
  position: V3;
  yaw: number;
  pitch: number;
  roll: number;
  /** Focal length in millimetres. */
  lens: number;
  focus: number;
  exposure: number;
}

const DT = 1 / 120;
const HALF_WIDTH = 18;
const G = 9.81;

const value = (k: number | Keys | undefined, t: number, other: number): number => (k === undefined ? other : typeof k === 'number' ? k : along(k, t));
const wrap = (a: number): number => a - 2 * Math.PI * Math.round(a / (2 * Math.PI));

/** Vertical angle of view in degrees of a focal length. A picture narrower than 16:9 keeps the width, a wider one the height. */
export const fieldOf = (lens: number, aspect: number): number => (Math.atan(HALF_WIDTH / Math.min(aspect, 16 / 9) / lens) * 360) / Math.PI;

/** How each rig handles. `reach` rad/s² of the pan, `late` seconds of reaction, `slack` share of the half picture left uncorrected. */
const HANDLING: Readonly<Record<Rig, { stiffness: number; damping: number; late: number; slack: number; body: number }>> = {
  sticks: { stiffness: 11, damping: 0.92, late: 0.2, slack: 0.05, body: 0 },
  jib: { stiffness: 6, damping: 0.88, late: 0.24, slack: 0.06, body: 0.12 },
  shoulder: { stiffness: 26, damping: 0.72, late: 0.17, slack: 0.045, body: 1 },
};

/** Unsteadiness of the ankles, rad/s². Gives a sway of about 5 mm at the shoulder, as force plates measure it. */
const PULL = 0.3;
/** Unsteadiness of the arms that point the camera, rad/s². */
const ARMS = 0.13;

/**
 * Standing is falling and catching oneself: an upright pendulum, held by ankles that answer late and not exactly. The
 * only chance in it is the unsteadiness of the muscle. Everything on top has a clock: breath and pulse.
 */
class Stance {
  private angle = 0;
  private rate = 0;
  private push = 0;
  private readonly seen: number[] = [];
  constructor(private readonly rng: Rng) {}

  /** Lean of the body in radians. */
  step(): number {
    this.seen.push(this.angle);
    const late = this.seen.length > 22 ? this.seen.shift()! : 0;
    // Muscle noise is slow: about half a second.
    this.push += (this.rng.range(-1, 1) * 0.55 - this.push) * (DT / 0.5) * 3;
    const height = 1;
    const ankle = -(G / height) * 1.32 * late - 3.4 * this.rate + this.push * PULL;
    this.rate += ((G / height) * this.angle + ankle) * DT;
    this.angle += this.rate * DT;
    return this.angle;
  }
}

export class Take {
  private readonly frames: Frame[] = [];

  constructor(readonly brief: Brief) {
    const { rig, seconds, subject, lens, seed } = brief;
    const rng = new Rng(seed);
    const hand = HANDLING[rig];
    const side = new Stance(rng.fork());
    const fore = new Stance(rng.fork());
    const breathRate = rng.range(0.21, 0.27);
    const pulseRate = rng.range(1.05, 1.3);
    const place = (t: number): V3 => ('x' in brief.place ? brief.place : alongPath(brief.place, t));
    const target = typeof subject === 'function' ? subject : (): V3 => subject;
    const level = ((brief.tilt ?? 0) * Math.PI) / 180;

    /** The view that puts the subject where it belongs. */
    const aim = (t: number, from: V3): { yaw: number; pitch: number; half: number } => {
      const to = target(t);
      const d = { x: to.x - from.x, y: to.y - from.y, z: to.z - from.z };
      const f = value(lens, t, 35);
      const x = (value(brief.frame?.x, t, 0) * HALF_WIDTH) / f;
      const y = (value(brief.frame?.y, t, 0) * HALF_WIDTH * 9) / 16 / f;
      const yaw = Math.atan2(-d.x, -d.z) + Math.atan(x);
      const pitch = Math.atan2(d.y, Math.hypot(d.x, d.z)) - Math.atan(y);
      return { yaw, pitch, half: HALF_WIDTH / f };
    };

    // The operator is already standing there when the shot begins. The first seconds are theirs alone.
    const lead = 3;
    let body = place(0);
    const first = aim(0, body);
    let yaw = first.yaw;
    let pitch = first.pitch;
    let yawRate = 0;
    let pitchRate = 0;
    let correcting = false;
    let armYaw = 0;
    let armPitch = 0;
    let velocity = { x: 0, y: 0, z: 0 };
    let walked = 0;
    let distance = Math.hypot(target(0).x - body.x, target(0).y - body.y, target(0).z - body.z);
    const seen: { yaw: number; pitch: number }[] = [];
    const lateTicks = Math.round(hand.late / DT);
    // Hands swing a longer lens with more care, and it shows every bit of them.
    for (let i = Math.round(-lead / DT); i <= Math.ceil(seconds / DT) + 1; i++) {
      const t = Math.max(0, i * DT);
      const time = i * DT + lead;

      // The body or the arm follows the marked way as a mass on a damped spring: it starts late and settles.
      const mark = place(t);
      const pull = rig === 'jib' ? 5 : rig === 'shoulder' ? 30 : 400;
      const drag = 2 * Math.sqrt(pull) * (rig === 'jib' ? 0.95 : 1);
      velocity = {
        x: velocity.x + ((mark.x - body.x) * pull - velocity.x * drag) * DT,
        y: velocity.y + ((mark.y - body.y) * pull - velocity.y * drag) * DT,
        z: velocity.z + ((mark.z - body.z) * pull - velocity.z * drag) * DT,
      };
      body = { x: body.x + velocity.x * DT, y: body.y + velocity.y * DT, z: body.z + velocity.z * DT };

      // The eye at the finder: sees the error late, lets small ones be, then corrects until it is right.
      const want = aim(t, body);
      seen.push({ yaw: wrap(want.yaw - yaw), pitch: want.pitch - pitch });
      const saw = seen.length > lateTicks ? seen.shift()! : { yaw: 0, pitch: 0 };
      const off = Math.hypot(saw.yaw, saw.pitch) / want.half;
      if (off > hand.slack) correcting = true;
      else if (off < hand.slack * 0.35) correcting = false;
      const gain = correcting ? 1 : 0.18;
      const k = hand.stiffness;
      const c = 2 * Math.sqrt(k) * hand.damping;
      // Arms wander until the eye minds.
      armYaw += (rng.range(-1, 1) - armYaw) * DT * 4;
      armPitch += (rng.range(-1, 1) - armPitch) * DT * 4;
      yawRate += (saw.yaw * k * gain - yawRate * c + armYaw * ARMS * hand.body * 10) * DT;
      pitchRate += (saw.pitch * k * gain - pitchRate * c + armPitch * ARMS * hand.body * 7) * DT;
      yaw += yawRate * DT;
      pitch += pitchRate * DT;

      // The body under the camera.
      const leanSide = side.step();
      const leanFore = fore.step();
      const breath = Math.sin(2 * Math.PI * breathRate * time);
      // Air is held a little after breathing out, so the wave is not even.
      const chest = 0.0032 * (breath + 0.3 * Math.sin(4 * Math.PI * breathRate * time + 0.8));
      const beat = (time * pulseRate) % 1;
      const pulse = 0.00022 * Math.exp(-(((beat - 0.12) / 0.05) ** 2)) - 0.00012 * Math.exp(-(((beat - 0.25) / 0.07) ** 2));
      const speed = Math.hypot(velocity.x, velocity.z);
      walked += speed * DT;
      const step = rig === 'shoulder' ? Math.min(1, speed / 0.8) : 0;
      const stride = (walked / 0.7) * Math.PI; // 0.7 m a step

      if (i < 0) continue;
      // The camera sits 1.5 m over the ankles. A lean moves it and turns it; arms and neck take most of the turn out.
      const rx = Math.cos(yaw);
      const rz = -Math.sin(yaw);
      const { body: b } = hand;
      const sway = b * 1.5 * leanSide + step * 0.011 * Math.sin(stride);
      const surge = b * 1.5 * leanFore;
      const f = value(lens, t, 35);
      const to = target(t);
      const wantFocus = value(brief.focus, t, Math.hypot(to.x - body.x, to.y - body.y, to.z - body.z));
      // Fingers on the ring arrive a third of a second after the thing has moved.
      distance += (wantFocus - distance) * (1 - Math.exp(-DT / 0.14));
      this.frames.push({
        position: { x: body.x + rx * sway + rz * surge, y: body.y + b * chest + step * 0.014 * Math.abs(Math.sin(stride)), z: body.z + rz * sway - rx * surge },
        yaw: yaw + b * (leanSide * 0.16 + step * 0.003 * Math.sin(stride + 0.6)),
        pitch: pitch + b * (leanFore * 0.2 + chest * 0.35 + pulse + step * 0.0035 * Math.cos(2 * stride)),
        roll: level + b * (leanSide * 0.5 + step * 0.004 * Math.sin(stride)),
        lens: f, focus: distance, exposure: value(brief.exposure, t, 0),
      });
    }
  }

  at(t: number): Frame {
    const x = Math.min(Math.max(0, t / DT), this.frames.length - 1.001);
    const a = this.frames[Math.floor(x)]!;
    const b = this.frames[Math.floor(x) + 1] ?? a;
    const s = x % 1;
    const m = (p: number, q: number): number => p + (q - p) * s;
    return {
      position: { x: m(a.position.x, b.position.x), y: m(a.position.y, b.position.y), z: m(a.position.z, b.position.z) },
      yaw: m(a.yaw, b.yaw), pitch: m(a.pitch, b.pitch), roll: m(a.roll, b.roll), lens: m(a.lens, b.lens), focus: m(a.focus, b.focus), exposure: m(a.exposure, b.exposure),
    };
  }
}
