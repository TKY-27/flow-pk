/** Runs the pose engine on simulated movement at a display rate and measures what can give a body away. */
import { Motion } from '../../src/character/motion';
import { PLAIN } from '../../src/character/poses';
import { Rig, SIDES, type Side } from '../../src/character/rig';
import { Quaternion, Vector3 } from '../../src/character/math';
import type { CollisionWorld } from '../../src/sim/collision';
import type { InputFrame, PlayerSnapshot } from '../../src/sim/contract';
import { interpolate, Player } from '../../src/sim/player';

export interface Step { foot: Side; verb: string; at: number; slide: number; off: number; miss: number; speed: number }
export interface Hold { hand: Side; verb: string; at: number; error: number; settle: number; announced: boolean; time: number;
  /** Furthest the simulated hold lay beyond the reach of the arm, and for how long. */
  beyond: number; beyondTime: number }
export interface Pop { joint: string; verb: string; at: number; value: number }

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
  /** Share of running frames with a hand in the picture, both hands, a shoe. */
  seen: { frames: number; one: number; both: number; shoe: number };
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

const NAMES = { hip: 'thigh', knee: 'calf', ankle: 'foot' } as const;

export class Probe {
  readonly motion: Motion;
  readonly report: Report = { frames: 0, away: [], steps: [], holds: [], pops: [], rates: {}, seen: { frames: 0, one: 0, both: 0, shoe: 0 }, cpu: [] };
  private readonly feet = SIDES.map(() => ({ on: false, since: 0, start: new Vector3(), last: new Vector3(), slide: 0, off: 0, miss: 0, verb: '', speed: 0, at: 0  }));
  private readonly hands = SIDES.map(() => ({ on: false, error: 0, settle: 0, since: 0, verb: '', at: 0, announced: false, warned: false, beyond: 0, beyondTime: 0, point: new Vector3() }));
  private readonly ends = [...SIDES, ...SIDES].map(() => ({ p: new Vector3(), v: new Vector3(), n: 0 }));
  private readonly turns = new Map<number, Quaternion>();
  private readonly eyes: { fov: number; pitch: number } = { fov: 74, pitch: 0 };

  constructor(readonly rig: Rig, world: CollisionWorld) {
    this.motion = new Motion(rig, world, PLAIN);
  }

  frame(s: PlayerSnapshot, dt: number): void {
    const { motion, rig, report } = this;
    const t0 = performance.now();
    motion.update(s, dt);
    motion.localise();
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
        if (leg0.travel < 1 || leg0.early >= 0) report.away.push(dt);
        else f.since += dt;
        const there = leg0.travel >= 1 && leg0.early < 0;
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
          before.copy(local);
        } else this.turns.set(j, local.clone());
      }
    }
    if ((s.verb === 'run' || s.verb === 'sprint') && speed > 3) this.look(s);
  }

  /** What the camera would show of the body in a level gaze. */
  private look(s: PlayerSnapshot): void {
    const { motion, rig, report, eyes } = this;
    const { p, q } = motion.pose;
    const pitch = s.viewPitch + s.head.pitch + eyes.pitch;
    const turn = new Quaternion().setFromAxisAngle(new Vector3(0, 1, 0), s.viewYaw + s.head.yaw).multiply(new Quaternion().setFromAxisAngle(new Vector3(1, 0, 0), pitch)).invert();
    const eye = new Vector3(s.head.position.x, s.head.position.y - motion.sink.x, s.head.position.z);
    const tan = Math.tan((eyes.fov * Math.PI) / 360);
    const inside = (w: Vector3): boolean => {
      const v = w.sub(eye).applyQuaternion(turn);
      return v.z < -0.05 && Math.abs(v.y / v.z) < tan && Math.abs(v.x / v.z) < (tan * 16) / 9;
    };
    const hands = SIDES.map((side) => {
      const { fingers, knuckle, hand } = rig.arms[side];
      return [0, 0.045].some((d) => inside(knuckle.clone().addScaledVector(fingers, d).applyQuaternion(q[hand]!).add(p[hand]!)));
    });
    report.seen.frames++;
    if (hands[0] || hands[1]) report.seen.one++;
    if (hands[0] && hands[1]) report.seen.both++;
    if (SIDES.some((side) => inside(p[rig.legs[side].toes]!.clone()))) report.seen.shoe++;
  }
}

const w1 = new Vector3();
const q1 = new Quaternion();
/** Knuckle position a press asks for; the palm may lift off behind it. */
function knuckleOf(grip: Motion['arms']['left']['grip'], arm: Rig['arms']['left'], shoulder: Vector3): Vector3 {
  grip.place(shoulder, w1, q1);
  return arm.knuckle.clone().applyQuaternion(q1).add(w1);
}

/** Simulates `seconds` and shows them at `fps`. */
export function play(world: CollisionWorld, rig: Rig, player: Player, input: (p: Player) => InputFrame, seconds: number, fps = 60): Report {
  const probe = new Probe(rig, world);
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
