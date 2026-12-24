/** Runs the pose engine on simulated movement at a display rate and measures what can give a body away. */
import { Motion } from '../../src/character/motion';
import { PLAIN } from '../../src/character/poses';
import { Rig, SIDES, type Side } from '../../src/character/rig';
import { Quaternion, Vector3 } from '../../src/character/math';
import type { CollisionWorld } from '../../src/sim/collision';
import type { Contact, InputFrame, PlayerSnapshot } from '../../src/sim/contract';
import { interpolate, Player } from '../../src/sim/player';

export interface Step { foot: Side; verb: string; at: number; slide: number; off: number; miss: number; speed: number }
export interface Hold { hand: Side; verb: string; at: number; error: number; settle: number; announced: boolean; time: number;
  /** Furthest the simulated hold lay beyond the reach of the arm, and for how long. */
  beyond: number; beyondTime: number }
export interface Pop { joint: string; verb: string; at: number; value: number }

/** Place in the picture, −1..1 from the left and from the bottom; `inside` when a finger, the knuckles or a toe show. */
export interface Spot { x: number; y: number; inside: boolean; active: boolean; eta: number; /** Metres the arm is too short. */ miss: number }
export interface Sight { at: number; verb: string; mode: string; gaze: number; hands: Spot[]; shoes: Spot[] }

export interface Report {
  frames: number;
  steps: Step[];
  stood?: number;
  /** Seconds during which the simulation has a foot down and the picture has not. */
  away: number[];
  holds: Hold[];
  /** Largest acceleration of a limb end relative to the trunk, m/s², by moment. */
  pops: Pop[];
  /** Largest angular speed per joint and verb, degrees per second. */
  rates: Record<string, number>;
  /** Frames in which a joint turns faster than a trained person's does in the same kind of movement. */
  rushed: { joint: string; verb: string; at: number; rate: number }[];
  /** Share of running frames with a hand in the picture, both hands, a shoe. */
  seen: { frames: number; one: number; both: number; shoe: number };
  /** What the camera shows of hands and shoes, frame by frame. */
  sights: Sight[];
  cpu: number[];
}

/** Rest offsets out of a character file, without a browser. */
export function offsetsOf(glb: Uint8Array): number[] {
  const view = new DataView(glb.buffer, glb.byteOffset);
  const json = JSON.parse(new TextDecoder().decode(glb.subarray(20, 20 + view.getUint32(12, true)))) as { nodes: { translation?: number[] }[]; skins: { joints: number[] }[] };
  return json.skins[0]!.joints.flatMap((j) => json.nodes[j]!.translation ?? [0, 0, 0]);
}

export function rigOf(glb: Uint8Array): Rig {
  const offsets = offsetsOf(glb);
  return new Rig(offsets, 1.66 / new Rig(offsets).eyeHeight);
}

/** Degrees per second. Sprinting reaches about 800 in the hip, 1200 in the knee, 1100 in the ankle; a third is added for hurry. */
const FASTEST = { hip: 1200, knee: 1700, ankle: 1600, shoulder: 1800, elbow: 2200, wrist: 2200 } as const;
const NAMES = { hip: 'thigh', knee: 'calf', ankle: 'foot' } as const;

export class Probe {
  readonly motion: Motion;
  readonly report: Report = { frames: 0, away: [], steps: [], holds: [], pops: [], rates: {}, rushed: [], seen: { frames: 0, one: 0, both: 0, shoe: 0 }, sights: [], cpu: [] };
  private readonly feet = SIDES.map(() => ({ on: false, since: 0, start: new Vector3(), last: new Vector3(), slide: 0, off: 0, miss: 0, verb: '', speed: 0, at: 0  }));
  private readonly hands = SIDES.map(() => ({ on: false, error: 0, settle: 0, since: 0, verb: '', at: 0, announced: false, warned: false, beyond: 0, beyondTime: 0, point: new Vector3() }));
  private readonly ends = [...SIDES, ...SIDES].map(() => ({ p: new Vector3(), v: new Vector3(), n: 0 }));
  private readonly turns = new Map<number, Quaternion>();

  /** `gaze`: pitch added to that of the input, radians. */
  constructor(readonly rig: Rig, world: CollisionWorld, private readonly gaze = 0) {
    this.motion = new Motion(rig, world, PLAIN, true);
    this.motion.carried = 1;
  }

  frame(s: PlayerSnapshot, dt: number): void {
    const { motion, rig, report } = this;
    const t0 = performance.now();
    motion.update(s, dt);
    motion.localise(dt);
    report.cpu.push(performance.now() - t0);
    report.frames++;
    if (s.contacts.leftFoot.active || s.contacts.rightFoot.active) report.stood = (report.stood ?? 0) + dt;
    const at = s.tick / 120;
    const { p, q } = motion.pose;
    const speed = Math.hypot(s.velocity.x, s.velocity.z);
    for (let i = 0; i < p.length; i++) if (!Number.isFinite(p[i]!.x + q[i]!.x)) throw new Error(`Joint ${i} is not finite at ${at} s in ${s.verb}`);

    SIDES.forEach((side, i) => {
      const leg = rig.legs[side];
      const c = s.contacts[side === 'left' ? 'leftFoot' : 'rightFoot'];
      const f = this.feet[i]!;
      // A hold that moves from one tick to the next is a new hold.
      if (f.on && !c.sliding && f.last.distanceTo(new Vector3(c.point.x, c.point.y, c.point.z)) > 0.03) {
        if (f.since > 0.07) report.steps.push({ foot: side, verb: f.verb, at: f.at, slide: f.slide, off: f.off, miss: f.miss, speed: f.speed });
        f.on = false;
      }
      f.last.set(c.point.x, c.point.y, c.point.z);
      const heel = leg.heel.clone().applyQuaternion(q[leg.foot]!).add(p[leg.foot]!);
      const ball = leg.ball.clone().sub(leg.toeJoint).applyQuaternion(q[leg.toes]!).add(p[leg.toes]!);
      if (c.active && !c.sliding && f.on) {
        const leg0 = motion.legs[side];
        // A foot still on its way, or one that had to leave early, is late or gone, not sliding.
        const there = leg0.early < 0 && ball.distanceTo(new Vector3(c.point.x, c.point.y, c.point.z).add(leg0.pin)) < 0.05 + leg0.miss;
        if (there) f.since += dt;
        else report.away.push(dt);
        // The sole counts from the moment it has arrived. The lower of heel and ball carries the weight.
        const onBall = ball.y <= heel.y + 0.004;
        const point = onBall ? ball : heel;
        if (there && f.since > 0.07) {
          if (f.start.lengthSq() === 0) f.start.copy(ball);
          if (onBall) f.slide = Math.max(f.slide, point.distanceTo(f.start));
          f.miss = Math.max(f.miss, motion.legs[side].miss);
        }
        f.off = Math.hypot(ball.x - c.point.x, ball.z - c.point.z);
      } else {
        if (f.on && f.since > 0.07) report.steps.push({ foot: side, verb: f.verb, at: f.at, slide: f.slide, off: f.off, miss: f.miss, speed: f.speed });
        Object.assign(f, { on: c.active && !c.sliding, since: 0, slide: 0, off: 0, miss: 0, verb: s.verb, at, speed });
        f.start.set(0, 0, 0);
      }

      const arm = rig.arms[side];
      const h = s.contacts[side === 'left' ? 'leftHand' : 'rightHand'];
      const g = this.hands[i]!;
      if (g.on && !h.sliding && g.point.distanceTo(new Vector3(h.point.x, h.point.y, h.point.z)) > 0.03) {
        report.holds.push({ hand: side, verb: g.verb, at: g.at, error: g.error, settle: g.settle, announced: g.announced, time: g.since, beyond: g.beyond, beyondTime: g.beyondTime });
        g.on = false;
        g.warned = false;
      }
      g.point.set(h.point.x, h.point.y, h.point.z);
      if (h.active && g.on) {
        g.since += dt;
        const a = motion.arms[side];
        const wrist = new Vector3();
        a.grip.place(p[arm.upper]!, wrist, new Quaternion());
        const error = a.grip.kind === 'press' ? arm.knuckle.clone().applyQuaternion(q[arm.hand]!).add(p[arm.hand]!).distanceTo(knuckleOf(a.grip, arm, p[arm.upper]!)) : wrist.distanceTo(p[arm.hand]!);
        g.beyond = Math.max(g.beyond, a.miss);
        if (a.miss > 0.005) g.beyondTime += dt;
        else {
          if (error > 0.02) g.settle = g.since;
          if (g.since - g.beyondTime > (g.announced ? 0.05 : 0.28)) g.error = Math.max(g.error, error);
        }
      } else {
        if (g.on) report.holds.push({ hand: side, verb: g.verb, at: g.at, error: g.error, settle: g.settle, announced: g.announced, time: g.since, beyond: g.beyond, beyondTime: g.beyondTime });
        Object.assign(g, { on: h.active, beyond: 0, beyondTime: 0, error: 0, settle: 0, since: 0, verb: s.verb, at, announced: g.warned });
      }
      g.warned = h.eta >= 0;
    });

    // Jumps show as acceleration no limb has. Relative to the trunk, so the run itself does not count.
    const hips = p[1]!;
    const back = q[1]!.clone().invert();
    [rig.legs.left.foot, rig.legs.right.foot, rig.arms.left.hand, rig.arms.right.hand].forEach((j, i) => {
      const e = this.ends[i]!;
      const now = p[j]!.clone().sub(hips).applyQuaternion(back);
      const v = now.clone().sub(e.p).multiplyScalar(1 / dt);
      if (e.n > 1) report.pops.push({ joint: ['leftFoot', 'rightFoot', 'leftHand', 'rightHand'][i]!, verb: s.verb, at, value: v.distanceTo(e.v) / dt });
      e.p.copy(now);
      e.v.copy(v);
      e.n++;
    });
    for (const side of SIDES) {
      const list = { ...Object.fromEntries(Object.entries(NAMES).map(([k, v]) => [k, rig.legs[side][v]])), shoulder: rig.arms[side].upper, elbow: rig.arms[side].fore, wrist: rig.arms[side].hand } as Record<string, number>;
      for (const [name, j] of Object.entries(list)) {
        const local = motion.pose.local[j]!;
        const before = this.turns.get(j);
        if (before) {
          const rate = (local.angleTo(before) * 180) / Math.PI / dt;
          const key = `${name} ${s.verb}`;
          report.rates[key] = Math.max(report.rates[key] ?? 0, rate);
          if (rate > FASTEST[name as keyof typeof FASTEST]) report.rushed.push({ joint: `${side} ${name}`, verb: s.verb, at, rate });
          before.copy(local);
        } else this.turns.set(j, local.clone());
      }
    }
    const sight = this.look(s);
    report.sights.push(sight);
    if ((s.verb !== 'run' && s.verb !== 'sprint') || speed <= 3) return;
    const shown = sight.hands.filter((h) => h.inside).length;
    report.seen.frames++;
    if (shown > 0) report.seen.one++;
    if (shown > 1) report.seen.both++;
    if (sight.shoes.some((h) => h.inside)) report.seen.shoe++;
  }

  /** The body through the camera of `Actor.camera` and the lens the game starts with: 104 degrees wide, 16:9, slightly barrelled. */
  private look(s: PlayerSnapshot): Sight {
    const { motion, rig } = this;
    const { p, q } = motion.pose;
    const yaw = new Quaternion().setFromAxisAngle(UP, s.viewYaw);
    const nod = new Quaternion().setFromAxisAngle(RIGHT, s.viewPitch + this.gaze);
    const neck = EYES.clone().applyQuaternion(nod).applyQuaternion(yaw).sub(EYES.clone().applyQuaternion(new Quaternion().setFromAxisAngle(UP, s.yaw)));
    const eye = new Vector3(s.head.position.x, s.head.position.y - motion.sink.x, s.head.position.z).addScaledVector(neck, Math.abs(s.torsoPitch) > 1.2 ? 0 : 0.8);
    const pitch = s.viewPitch + this.gaze + s.head.pitch;
    const turn = new Quaternion().setFromAxisAngle(UP, s.viewYaw + s.head.yaw).multiply(new Quaternion().setFromAxisAngle(RIGHT, pitch)).multiply(new Quaternion().setFromAxisAngle(new Vector3(0, 0, 1), -s.head.roll)).invert();
    const spot = (points: Vector3[], c: Contact, miss = 0): Spot => {
      const at = points.map((w) => {
        const v = w.sub(eye).applyQuaternion(turn);
        if (v.z > -0.05) return { x: 9, y: -9 };
        const x = v.x / -v.z / LENS.centre;
        const y = v.y / -v.z / LENS.centre;
        const r = 4 * LENS.k * (x * x + y * y);
        const s = r > 1e-9 ? (Math.sqrt(1 + r) - 1) / (r / 2) : 1;
        return { x: (x * s * 9) / 16, y: y * s };
      });
      const best = at.reduce((a, b) => (Math.max(Math.abs(b.x), Math.abs(b.y)) < Math.max(Math.abs(a.x), Math.abs(a.y)) ? b : a));
      return { ...best, inside: Math.abs(best.x) < SEEN && Math.abs(best.y) < SEEN, active: c.active, eta: c.eta, miss };
    };
    return {
      at: s.tick / 120, verb: s.verb, mode: s.mode, gaze: (pitch * 180) / Math.PI,
      hands: SIDES.map((side) => {
        const { fingers, knuckle, hand } = rig.arms[side];
        return spot([0, 0.045].map((d) => knuckle.clone().addScaledVector(fingers, d).applyQuaternion(q[hand]!).add(p[hand]!)), s.contacts[side === 'left' ? 'leftHand' : 'rightHand'], motion.arms[side].miss);
      }),
      shoes: SIDES.map((side) => spot([p[rig.legs[side].toes]!.clone()], s.contacts[side === 'left' ? 'leftFoot' : 'rightFoot'])),
    };
  }
}

/** A fingertip in the last pixels at the edge is there for the machine only. */
const SEEN = 0.9;
/** As in src/game/options.ts and Game.project. */
const LENS = { k: 0.055, centre: (Math.tan((104 * Math.PI) / 360) * (1 - 0.055 * (16 / 9) ** 2)) / (16 / 9) } as const;
const UP = new Vector3(0, 1, 0);
const RIGHT = new Vector3(1, 0, 0);
/** Eyes from the joint at the top of the neck, as in actor.ts. */
const EYES = new Vector3(0, 0.1, -0.1);
const w1 = new Vector3();
const q1 = new Quaternion();
/** Knuckle position a press asks for; the palm may lift off behind it. */
function knuckleOf(grip: Motion['arms']['left']['grip'], arm: Rig['arms']['left'], shoulder: Vector3): Vector3 {
  grip.place(shoulder, w1, q1);
  return arm.knuckle.clone().applyQuaternion(q1).add(w1);
}

/** Simulates `seconds` and shows them at `fps`. */
export function play(world: CollisionWorld, rig: Rig, player: Player, input: (p: Player) => InputFrame, seconds: number, fps = 60, gaze = 0): Report {
  const probe = new Probe(rig, world, gaze);
  let before = player.snapshot();
  let after = before;
  let ticks = 0;
  for (let f = 1; f <= seconds * fps; f++) {
    const time = (f / fps) * 120;
    while (ticks < Math.floor(time + 1e-6)) {
      player.step(input(player));
      player.drain();
      before = after;
      after = player.snapshot();
      ticks++;
    }
    const alpha = time - ticks;
    const s = interpolate(before, after, Math.max(0, alpha));
    probe.frame(alpha < 1e-6 ? after : s, 1 / fps);
  }
  return probe.report;
}
