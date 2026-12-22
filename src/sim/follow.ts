import * as M from '../core/exact';
import { act } from './actions';
import type { Body, ModeRun } from './body';
import { DT, type Limb, type Mode } from './contract';
import { Down } from './down';
import { type Path, pathAt, pathTime, poseAt, push } from './path';
import { footAt, type Foothold } from './perceive';
import { Stride } from './stride';
import { BODY, FALL, G } from './tuning';
import { clamp, clamp01, dist, lenH, lerp, mad, mul, sub, UP, v3, yawOf, yawRight, type V3 } from './vec';

export interface Plan extends Path {
  then: (b: Body) => ModeRun;
  /** While feet are on a wall, a jump press between these times kicks off it instead. */
  kick?: { from: number; to: number; normal: V3; foot: 0 | 1 };
  /** Chest direction during the manoeuvre. */
  yaw?: number;
  /** Seconds for which the legs stay drawn up after the end, to clear a far edge. */
  tucked?: number;
  /** Full forward turns, for a roll. */
  turns?: { from: number; to: number };
}

/**
 * Executes a plan. The centre of mass follows the solved curve exactly, so hands and feet meet their contacts,
 * and a probe ahead of it aborts into an honest fall if the world disagrees with the plan.
 */
export class Follow implements ModeRun {
  readonly mode: Mode = 'path';
  private t = 0;
  private readonly total: number;

  constructor(
    b: Body,
    private readonly plan: Plan,
  ) {
    this.total = pathTime(plan);
    b.coming = null;
    b.act(plan.verb);
    b.technique = { verb: plan.verb, quality: plan.quality, error: plan.error, tick: b.tick };
    for (const limb of ['leftHand', 'rightHand', 'leftFoot', 'rightFoot'] as Limb[]) {
      const first = plan.contacts.find((c) => c.limb === limb && c.from <= 0);
      const live = b.contacts[limb];
      if (!first) b.lift(limb);
      // A limb that already holds on keeps its place. Only a far one lets go and takes a new grip.
      else if (live.active && !live.sliding && dist(live.point, first.point) < 0.4) {
        first.point = { ...live.point };
        first.normal = { ...live.normal };
      } else b.lift(limb);
    }
  }

  tick(b: Body): ModeRun | null {
    const spare = Math.max(0, this.t + DT - this.total);
    this.t = Math.min(this.total, this.t + DT);
    const t = this.t;
    const s = pathAt(this.plan, t);
    const delta = sub(s.p, b.p);
    const probe = b.world.sweep(b.p, { ...b.p, y: b.p.y + 0.12 }, 0.12, delta);
    if (probe) {
      // The plan was made against the same mesh, so this is rare: something moved in, or a sliver was missed.
      b.liftAll();
      b.spin = 0;
      b.shaken = 0.5;
      b.emit({ type: 'stumble', tick: b.tick, cause: 'clip', severity: clamp01(lenH(b.v) / 7) });
      b.act('stumble');
      const into = b.v.x * probe.normal.x + b.v.y * probe.normal.y + b.v.z * probe.normal.z;
      if (into < 0) b.v = mad(b.v, probe.normal, -into);
      // Folded up close to the ground, as in a roll, the body ends up lying there and has to get up again.
      const floor = footAt(b.world, b.p.x, b.p.z, b.p.y - 0.02, b.p.y - 0.75);
      if (floor) return new Down(0.05, floor.point.y);
      return new Stride('flight', { launched: true });
    }
    b.moved = true;
    b.p = s.p;
    b.v = s.v;
    b.force = s.force;
    b.apex = s.support === 'none' ? Math.max(b.apex, b.p.y) : b.p.y;

    for (const c of this.plan.contacts) {
      const live = b.contacts[c.limb];
      // A palm is down only while an arm of human length reaches it, a sole only while the leg does.
      // Turning round over an edge the chest is not yet where the arms would need it, so the palms wait for it to come lower.
      const arm = live.active ? BODY.arm : this.plan.verb === 'lower' ? BODY.touch - 0.12 : this.plan.exit === 'hang' ? BODY.arm : BODY.touch;
      const stretch =
        c.limb === 'leftHand' ? dist(c.point, b.shoulder(-1)) > arm : c.limb === 'rightHand' ? dist(c.point, b.shoulder(1)) > arm : dist(c.point, b.p) > BODY.leg + 0.1;
      if (t >= c.from && t < c.to && !stretch) {
        const fresh = !live.active;
        b.touch(c.limb, c.point, c.normal, c.surface, c.weight);
        if (fresh) this.announce(b, c.limb, s.force);
      } else if (live.active && t >= c.from && (stretch || (t >= c.to && t - DT < c.to))) b.lift(c.limb);
      // Almost there: the hand stays on its way until the arm is long enough.
      else if (t >= c.from && t < c.to && t - c.from < 0.3 && live.time > t - c.from) b.plan(c.limb, c.point, c.normal, c.surface, 0);
      else if (c.from > t && c.from - t < 0.8) b.plan(c.limb, c.point, c.normal, c.surface, c.from - t);
    }
    const pose = poseAt(this.plan.poses, t);
    b.pitch.to(pose.pitch, 26);
    b.roll.to(pose.roll, 26);
    b.stature.to(pose.stature);
    b.sideways.to(0);
    b.phase = t / this.total;
    if (this.plan.yaw !== undefined) b.face(this.plan.yaw, 8);
    if (this.plan.turns) {
      const { from, to } = this.plan.turns;
      const k = clamp01((t - from) / (to - from));
      b.spin = 2 * Math.PI * (k - M.sin(2 * Math.PI * k) / (2 * Math.PI) * 0.35);
    }

    const kick = this.plan.kick;
    if (kick && t >= kick.from && t <= kick.to && b.jumpPressed) {
      const off = act.kickOff(b, kick.normal, kick.foot);
      if (off) return off;
    }
    if (t < this.total - 1e-9) return null;
    b.spin = 0;
    if (this.plan.tucked) b.tucked = b.tick + Math.round(this.plan.tucked / DT);
    if (spare > 1e-6 && this.plan.exit !== 'hang') {
      // The plan ended part-way through the tick: coast through the rest of it.
      const fall = this.plan.exit === 'air' ? G * spare : 0;
      b.move(mul({ ...b.v, y: b.v.y - fall / 2 }, spare));
      b.v = { ...b.v, y: b.v.y - fall };
    }
    return this.plan.then(b);
  }

  private announce(b: Body, limb: Limb, force: V3): void {
    const load = Math.max(0.4, Math.hypot(force.x, force.y, force.z) / G);
    if (limb === 'leftHand' || limb === 'rightHand') b.handEvent(limb, this.plan.exit === 'hang' ? 'grab' : 'push', load);
    else {
      const wall = b.contacts[limb].normal.y < 0.5;
      b.step(limb === 'leftFoot' ? 0 : 1, wall ? 'wall' : 'plant', load);
    }
  }
}

/** A shoulder roll out of a fall, or null when there is no room for one. With a wall close ahead it is a short, slow one. */
export function rollFrom(b: Body, hold: Foothold, impact: number): ModeRun | null {
  // Rolled at the right moment a fall costs next to nothing, which is what a roll is for.
  const full = Math.max(b.wishSpeed > 3 ? 3.4 : 2.4, b.speed * (1.01 - 0.004 * impact - 0.07 * (1 - timing(b))));
  // What the legs can take alone they take, sooner than a short roll costs the run.
  const short = impact < FALL.legs * lerp(0.8, 1, b.condition) && b.speed > 3 ? [] : [Math.max(2.4, full * 0.6), 2];
  for (const speed of [full, ...short]) {
    const roll = rollAt(b, hold, impact, speed);
    if (roll) return roll;
  }
  return null;
}

/** How well the press fits the landing, 0..1: best in the moment before the impact, worse the longer it was held. */
const timing = (b: Body): number => clamp01(1.15 - Math.abs(b.crouchPressAge === Infinity ? 0.3 : b.crouchPressAge) * 1.6);

function rollAt(b: Body, hold: Foothold, impact: number, speed: number): ModeRun | null {
  const dir = b.speed > 0.8 ? b.heading : b.intent;
  const entry = Math.min(b.speed, speed * 1.8);
  const drop = b.p.y - (hold.point.y + 0.36);
  if (drop < 0.05) return null;
  const down = clamp((2 * drop) / Math.max(impact, 2.5), 0.1, 0.3);
  // Upside down a third of a second after the feet touch, eyes level again after a bit more than one.
  const over = 0.52;
  const up = 0.42;
  const enter = (Math.max(entry, 1.2) + speed) / 2;
  const low = mad(b.p, dir, enter * down);
  low.y = hold.point.y + 0.36;
  const reach = mad(low, dir, speed * over);
  const ground = footAt(b.world, reach.x, reach.z, low.y + 0.3, low.y - 0.9);
  if (!ground) return null;
  reach.y = ground.point.y + 0.4;
  const end = mad(reach, dir, speed * up);
  const floor = footAt(b.world, end.x, end.z, reach.y + 0.3, reach.y - 1);
  if (!floor) return null;
  end.y = floor.point.y + BODY.stand * 0.9;
  const travel = sub(reach, low);
  if (b.world.sweep(low, { ...low, y: low.y + 0.05 }, 0.24, travel)) return null;
  if (!b.fits(end, false)) return null;
  const v = mul(dir, speed);
  const flat = v3();
  const slope = travel.y / over;
  const tilted = v3(v.x, slope, v.z);
  const right = yawRight(yawOf(dir));
  const hands = mad(low, dir, 0.56);
  hands.y = hold.point.y;
  const lean = b.rng.next() < 0.5 ? -1 : 1;
  const quality = timing(b);
  b.takeCrouch();
  const contacts: Plan['contacts'] = [];
  const place = (limb: Limb, at: V3, y: number, from: number, to: number, weight: number): void => {
    const spot = footAt(b.world, at.x, at.z, y + 0.3, y - 0.3);
    if (spot) contacts.push({ limb, from, to, ...spot, weight });
  };
  for (const s of [-1, 1]) {
    place(s < 0 ? 'leftHand' : 'rightHand', mad(hands, right, s * 0.17), hold.point.y, down * 0.8, down + over * 0.35, 0.25);
    const at = s < 0 ? down + over * 0.85 : down + over;
    place(s < 0 ? 'leftFoot' : 'rightFoot', mad(mad(reach, dir, s < 0 ? 0.15 : 0.45), right, s * 0.1), ground.point.y, at, down + over + up, 0.5);
  }
  return new Follow(b, {
    verb: 'roll',
    segments: [
      push('legs', { p: b.p, v: b.v }, { p: low, v: tilted }, down, v3(0, -G, 0), flat),
      push('legs', { p: low, v: tilted }, { p: reach, v }, over, flat, flat),
      // Out of the roll the body is still rising into the first step.
      push('legs', { p: reach, v }, { p: end, v: { ...v, y: 0.9 } }, up, flat, v3(0, -G, 0)),
    ],
    contacts,
    poses: [
      { t: 0, pitch: 0.5, roll: 0, stature: 0.8 },
      // Over one shoulder and out over the opposite hip, never straight along the spine.
      { t: down, pitch: 0.7, roll: 0.4 * lean, stature: 0.37 },
      { t: down + over * 0.5, pitch: 0.6, roll: 0.85 * lean, stature: 0.38 },
      { t: down + over, pitch: 0.5, roll: 0, stature: 0.42 },
      { t: down + over + up, pitch: 0.15, roll: 0, stature: 0.92 },
    ],
    exit: 'ground',
    quality,
    error: 0,
    yaw: yawOf(dir),
    turns: { from: down * 0.3, to: down + over + up * 0.2 },
    then: (body) => {
      body.liftAll();
      body.normal = UP;
      return new Stride('flight', { leg: 0.92 });
    },
  });
}
