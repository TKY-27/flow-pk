import * as M from '../core/exact';
import { act } from './actions';
import { Body, footLimb, other, sideOf, type ModeRun } from './body';
import { Brace } from './brace';
import { DT, type LandingClass, type Mode } from './contract';
import { Down } from './down';
import { rollFrom } from './follow';
import type { Launch } from './launch';
import { type Ahead, edgeAhead, fly, footAt, type Foothold, LAND_LEG, lookAhead, PROFILE_STEP, STEP, supportWidth, topOf } from './perceive';
import { Slide } from './slide';
import { surfaceProps } from './surfaces';
import { BODY, FALL, FORCE, G, gait, RUN } from './tuning';
import { add, clamp, clamp01, clampLen, cross, dist, dot, len, lenH, lerp, mad, mul, norm, reject, sub, UP, v3, yawOf, yawRight, type V3 } from './vec';

/** A chosen landing: the flight was solved to put the feet exactly here. */
export interface Aim {
  point: V3;
  normal: V3;
  surface: number;
  /** Ticks until touchdown. */
  ticks: number;
  /** Land on both feet and stay, instead of running out. */
  stick: boolean;
}

/** Felt in the legs and arms of a four-metre drop: a dozen body weights for a few hundredths of a second. */
const LANDING_FORCE = 130;
/** Closer to square than this, pushing at a wall is no wish to go along it. Cosine of 23 degrees. */
const SQUARE = -0.92;
/** A sole is longer than a bevel or a coved strip, and stands level across it. Only a slope that goes on under both its ends is one. */
function spanned(b: Body, hold: Foothold): Foothold {
  const down = norm(v3(hold.normal.x, 0, hold.normal.z));
  const [low, high] = [0.14, -0.14].map((d) => footAt(b.world, hold.point.x + down.x * d, hold.point.z + down.z * d, hold.point.y + 0.3, hold.point.y - 0.3));
  if (!low || !high) return { ...hold, normal: { ...UP } };
  const slope = Math.max(0, Math.min(high.point.y - hold.point.y, hold.point.y - low.point.y)) / 0.14;
  return { ...hold, normal: norm(v3(down.x * slope, 1, down.z * slope)) };
}

/** Speed from which braking feet still stop within `d` metres. */
const brake = (d: number): number => Math.sqrt(2 * 6.6 * Math.max(0, d));
/** Seconds after the feet at which the palms go down in a deep landing, and by which they have left. */
const SLAP = { at: 0.165, until: 0.34 } as const;

/**
 * Everything done on the feet. Standing, walking, running, landing and falling are one mechanism: a foot is
 * planted on a real foothold, the leg pushes with a force that friction and strength allow, and the body flies
 * until the next foothold. A landing is a step with more to absorb.
 */
export class Stride implements ModeRun {
  private phase: 'stand' | 'stance' | 'flight';
  private foot: 0 | 1 = 0;
  private t = 0;
  private contactTime = 0.25;
  private flightTime = 0;
  private ay = 0;
  /** Height the leg works towards, as a share of standing height. Recovers after an absorbed landing. */
  private leg = 1;
  /** Speed to shed during this stance through the landing, m/s per unit of vertical impulse. */
  private drag = 0;
  private limit: number = FORCE.leg;
  private airTime = 0;
  private launched: boolean;
  private aim: Aim | null;
  private trail: 0 | 1 | null = null;
  /** Speed limit from what lies ahead. */
  private care = Infinity;
  /** What is left of a landing that went slightly wrong, 1 .. 0. The next steps come early and wide until it is gone. */
  private wobble = 0;
  /** Seconds since a landing deep enough to put the hands down, or −1. */
  private palms = -1;
  /** Sideways speed that takes the body past something slim. */
  private dodge: V3 | null = null;
  /** Outward normal of a wall the player is pushing against. */
  private wall: V3 | null = null;
  /** Steepness of the stairs or ramp just ahead, metres up per metre. */
  private climb = 0;
  /** Beam direction while balancing. */
  private beam: V3 | null = null;
  private nextGround = true;
  /** Share of standing height that fits under what is overhead here and a step ahead. */
  private duck = 1;
  /** The steps are being fitted to an edge ahead, and the next foot is the one that lands there. */
  private lined = false;
  private readonly brace = new Brace();
  private fitted = false;
  private asked = false;
  /** Time without getting anywhere in the air, and where that began. */
  private wedged = 0;
  private mark: V3 = v3(Infinity, 0, 0);
  /** Height of the previous foothold. */
  private lastY = Infinity;

  constructor(start: 'stand' | 'flight', launch: { aim?: Aim | null; foot?: 0 | 1; launched?: boolean; leg?: number; duck?: number } = {}) {
    this.phase = start;
    // Its own copy: the plan it comes from is shared between a player and the clones that try out inputs.
    this.aim = launch.aim ? { ...launch.aim } : null;
    this.foot = launch.foot ?? 0;
    this.launched = launch.launched ?? false;
    this.leg = launch.leg ?? 1;
    this.duck = launch.duck ?? 1;
  }

  get mode(): Mode {
    return this.phase === 'flight' && (this.launched || this.airTime > 0.22) ? 'air' : 'ground';
  }

  tick(b: Body): ModeRun | null {
    this.t += DT;
    if (b.shaken > 0) b.shaken -= DT;
    if (b.tick % 6 === 0 && this.phase !== 'flight') this.duck = headroom(b);
    const next = this.phase === 'stand' ? this.stand(b) : this.phase === 'stance' ? this.stance(b) : this.flight(b);
    if (next) return next;
    if (b.coming) this.setOut(b, b.coming);
    if (this.phase === 'stance' || (this.phase === 'flight' && !this.launched && this.airTime < 0.3)) this.aimFoot(b);
    if (this.balance(b)) return null;
    this.posture(b);
    this.brace.show(b);
    this.name(b);
    return null;
  }

  /** The hands set out for the holds of the manoeuvre that these strides lead to. */
  private setOut(b: Body, { holds, due }: NonNullable<Body['coming']>): void {
    const eta = (due - b.tick) * DT;
    if (eta < -0.1) b.coming = null;
    else if (eta < 0.8) for (const h of holds) b.plan(h.limb, h.point, h.normal, h.surface, eta);
  }

  /** Where the swinging foot is going. Chosen in mid-stride and corrected until just before it lands. */
  private goal: Foothold | null = null;

  /** Picks the next foothold while the other leg still carries, so that the foot can be aimed at it. */
  private aimFoot(b: Body): void {
    const foot = other(this.foot);
    const { x, z } = b.v;
    let eta = this.contactTime - this.t + this.flightTime;
    let y = b.p.y;
    if (this.phase === 'flight') {
      const ground = this.goal?.point.y ?? this.lastY;
      const rising = Math.max(0, b.v.y - 0.05) / G;
      // The foot comes down once the body no longer rises, or when a step meets it on the way up.
      const high = b.p.y + (G / 2) * rising ** 2 - ground - this.legReach(b, 0);
      if (b.p.y - ground > BODY.stand * 0.86 || rising === 0) eta = rising + (high > 0 ? Math.sqrt((2 * high) / G) : 0);
      else eta = 0;
      // Feet touch on a tick, so the body gets as far as the tick after.
      eta = Math.ceil(eta / DT) * DT;
      y = ground + Math.min(b.p.y - ground, this.legReach(b, 0));
    }
    if (!(eta < 0.5)) return;
    if (!this.goal || (eta > 0.05 && b.tick % 3 === 0)) this.goal = this.findFoot(b, foot, BODY.stand * 1.05, { x: b.p.x + x * eta, y, z: b.p.z + z * eta });
    if (this.goal) b.plan(footLimb(foot), this.goal.point, this.goal.normal, this.goal.surface, Math.max(0, eta));
  }

  /** The foothold for a foot that touches down now: the one it was aimed at, unless the body needs it elsewhere. */
  private footfall(b: Body, foot: 0 | 1, reach: number): Foothold | null {
    const now = this.findFoot(b, foot, reach);
    const { goal } = this;
    // A press changes where the foot has to go, and it comes down early for it.
    return now && goal && !b.jumpPressed && dist(goal.point, now.point) < 0.06 && b.p.y - goal.point.y <= reach + 0.01 ? goal : now;
  }

  /**
   * On something narrow the body is an inverted pendulum. Steps disturb it, ankles and arms correct it, and the
   * player helps by steering against the lean. Returns true when the player has just fallen off.
   */
  private balance(b: Body): boolean {
    if (!this.beam || this.phase === 'flight') {
      b.sway *= M.exp(-5 * DT);
      return false;
    }
    const reflex = 1.15 + 1.5 * b.can.steady + 2 * b.assist.balance;
    b.sway += (1.9 * b.sway - reflex * b.sway + 1.7 * b.input.moveX * (b.supportWidth < 0.35 ? 1 : 0)) * DT;
    if (Math.abs(b.sway) < 1) return false;
    const off = mul(yawRight(yawOf(this.beam)), Math.sign(b.sway) * (dot(this.beam, b.heading) >= 0 ? 1 : -1));
    b.emit({ type: 'stumble', tick: b.tick, cause: 'balance', severity: 0.6 });
    b.v = mad(mul(b.v, 0.5), off, 1.1);
    b.sway = Math.sign(b.sway) * 0.5;
    this.leave(b);
    this.launched = true;
    b.act('stumble');
    return true;
  }

  /** Pushing across something narrow: down from it where that does no harm, otherwise waiting on it for the jump. */
  private aside(b: Body): 'off' | 'wait' | null {
    if (!this.beam || b.wishSpeed === 0) return null;
    const along = Math.abs(dot(b.wish, this.beam));
    if (along > 0.95) return null;
    if (b.world.raycast(mad(b.p, b.wish, 0.6 / Math.sqrt(1 - along * along)), v3(0, -1, 0), BODY.stand + b.safeFall)) return 'off';
    return along < 0.6 ? 'wait' : null;
  }

  // Standing ---------------------------------------------------------------------------------------------------

  private stand(b: Body): ModeRun | null {
    const l = b.contacts.leftFoot;
    const r = b.contacts.rightFoot;
    // Pushed off the spot: a foot that is too far away steps back under the body.
    for (const c of [l, r]) if (c.active && dist(c.point, b.p) > BODY.leg + 0.08) b.lift(c === l ? 'leftFoot' : 'rightFoot');
    if (!l.active || !r.active) {
      // First tick on the ground: put both feet under the body.
      const feet = this.placeFeet(b);
      if (!feet) return this.leave(b);
    }
    if (b.speed > 1.3) {
      // Still moving: walk or run it out instead of freezing on the spot.
      this.beginStance(b, dot(sub(l.point, r.point), b.heading) > 0 ? 0 : 1);
      return this.stance(b);
    }
    const mid = mul(add(l.point, r.point), 0.5);
    const launch = this.tryAction(b, b.jumpWanted && (b.jumpPressed || b.tick % 12 === 0), 1);
    if (launch) return launch;
    // Look before the first step, but having just stopped at an edge (t = 0) do not think again in the same tick.
    if ((b.tick % 10 === 0 && this.t > 0) || (b.wishSpeed > 0 && this.care === Infinity)) this.watchOut(b);

    if (b.wishSpeed > 0 && this.care > 0.05 && this.aside(b) !== 'wait' && !(this.wall && dot(b.wish, this.wall) < SQUARE)) {
      // Push off from the foot that is further back.
      const back = dot(sub(l.point, r.point), b.wish) < 0 ? 0 : 1;
      this.beginStance(b, back, 0.2);
      return this.stance(b);
    }
    const height = BODY.stand * Math.min(this.duck, lerp(0.62, 1, b.input.crouch ? 0 : this.leg));
    this.leg = Math.min(1, this.leg + 1.6 * DT);
    const omega = 7;
    const ay = clamp((mid.y + height - b.p.y) * omega * omega - 2 * omega * b.v.y, -G, 25);
    const pull = sub(mid, b.p);
    const ah = clampLen(v3(pull.x * 40 - b.v.x * 11, 0, pull.z * 40 - b.v.z * 11), 0.7 * (ay + G) * surfaceProps(l.surface).sole);
    this.integrate(b, ah, ay);
    l.weight = r.weight = 0.5;
    // Shuffle the feet round when the chest has turned too far for them, or when they drifted apart.
    const across = norm(v3(r.point.x - l.point.x, 0, r.point.z - l.point.z), yawRight(b.yaw));
    if (this.t > 0.25 && (dot(across, yawRight(b.yaw)) < 0.6 || dist(l.point, r.point) > 0.6)) {
      this.foot = other(this.foot);
      const spot = mad(b.p, yawRight(b.yaw), sideOf(this.foot) * 0.12);
      const hold = footAt(b.world, spot.x, spot.z, b.p.y - 0.4, b.p.y - 1.4);
      if (hold) {
        b.lift(footLimb(this.foot));
        b.touch(footLimb(this.foot), hold.point, hold.normal, hold.surface, 0.5);
        b.step(this.foot, 'step', 0.9);
      }
      this.t = 0;
    }
    if (!footAt(b.world, b.p.x, b.p.z, b.p.y - 0.3, mid.y - 0.5) && dist(v3(mid.x, 0, mid.z), v3(b.p.x, 0, b.p.z)) > 0.35) return this.leave(b);
    return null;
  }

  private placeFeet(b: Body): boolean {
    let placed = 0;
    let base: Foothold | null = null;
    for (const foot of [0, 1] as const) {
      const limb = footLimb(foot);
      if (b.contacts[limb].active) {
        placed++;
        continue;
      }
      for (const w of [0.12, 0.06, 0]) {
        const s = mad(b.p, yawRight(b.yaw), sideOf(foot) * w);
        const hold = footAt(b.world, s.x, s.z, b.p.y - 0.35, b.p.y - BODY.leg - 0.06);
        if (!hold || (base && Math.abs(hold.point.y - base.point.y) > 0.45)) continue;
        b.touch(limb, hold.point, hold.normal, hold.surface, 0.5);
        base = hold;
        placed++;
        break;
      }
    }
    if (placed < 2) return false;
    this.support(b, b.contacts.leftFoot, this.beam ? yawOf(this.beam) : b.yaw);
    return true;
  }

  // Stance -----------------------------------------------------------------------------------------------------

  private beginStance(b: Body, foot: 0 | 1, minSpeed = 0): void {
    this.phase = 'stance';
    this.goal = null;
    this.foot = foot;
    this.t = 0;
    const v = Math.max(b.speed, minSpeed);
    // No two steps are alike, and the left one is always a little different from the right.
    const uneven = 1 + (foot === 0 ? 0.05 : -0.05) + b.rng.range(-0.06, 0.06);
    // When speeding up from rest the legs already turn over for the speed to come.
    const pace = gait(b.wishSpeed > v ? Math.min(b.wishSpeed, v + 2.4) : v);
    this.contactTime = pace.contact;
    this.flightTime = pace.flight * uneven;
    if (this.wobble > 0) {
      this.flightTime *= 1 - 0.5 * this.wobble;
      this.contactTime *= 1 - 0.12 * this.wobble;
      this.wobble = this.wobble > 0.15 ? this.wobble * 0.5 : 0;
    }
    // Uphill a step ends where the next tread is within the reach of a knee.
    if (this.climb > 0) this.flightTime = clamp(0.46 / this.climb / Math.max(1, v) - this.contactTime, 0.03, this.flightTime);
    this.limit = FORCE.leg;
    this.drag = 0;
    this.airTime = 0;
    this.launched = false;
    this.aim = null;
    this.asked = false;
    this.aheadY = null;
  }

  private stance(b: Body): ModeRun | null {
    const limb = footLimb(this.foot);
    const foot = b.contacts[limb];
    if (!foot.active) return this.leave(b);

    // Know whether there is another foothold before deciding to wait for it.
    this.groundAhead(b, foot.point);
    // Think once per footfall, and again when the button goes down.
    const ask = b.jumpWanted && (!this.asked || b.jumpPressAge === 0 || (b.jumpPressed && b.plantAt === null && b.tick % 5 === 0));
    if (ask || !b.jumpWanted) {
      b.plantAt = null;
      if (ask || b.tick % 4 === 0) b.coming = null;
      b.approach = Infinity;
    }
    if (ask) this.asked = true;
    const launch = this.tryAction(b, ask, clamp01(1 - this.t / this.contactTime));
    if (launch) return launch;
    if (ask && b.plantAt !== null && !this.lined) this.prepare(b, foot.point, b.plantAt);
    if (b.jumpPressAge === 0 && b.plantAt === null && this.nextGround && this.flightTime > 0.05 && !this.fitted) {
      // The press came too late for this foot: get the next one down quickly.
      this.contactTime = Math.min(this.contactTime, this.t + 0.045);
      this.flightTime = 0.05;
    }
    const waits = this.aside(b) === 'wait';
    if (waits) this.care = 0;
    if ((b.wishSpeed === 0 || waits) && b.speed < 0.35 && this.flightTime === 0 && this.t > 0.06) {
      if (this.placeFeet(b)) {
        this.phase = 'stand';
        this.t = 0;
        this.trail = null;
        return this.stand(b);
      }
    }

    if (b.tick % 8 === 0 && (this.care < Infinity || this.wall || this.dodge)) this.watchOut(b);
    // Coming to a stop, the last steps lose their flight.
    if (this.flightTime > 0 && Math.min(b.wishSpeed, this.care) < 1.6 && b.speed < 2.8) this.flightTime = 0;
    const rest = this.contactTime - this.t;
    const reach = dist(b.p, foot.point);
    const behind = dot(sub(b.p, foot.point), b.heading) > 0;
    if (rest <= DT * 0.5 || (reach > BODY.leg && behind) || reach > BODY.leg + 0.12) return this.toeOff(b);

    // Vertical: a smooth push from the present state to the take-off state this step needs.
    const height = BODY.stand * Math.min(this.duck, this.leg * (b.input.crouch && this.airTime === 0 ? 0.72 : 1));
    const ahead = this.groundAhead(b, foot.point);
    const rise = clamp(ahead - foot.point.y, -0.5, STEP);
    let y1 = foot.point.y + height + rise * (this.flightTime > 0 ? 0.6 : 0.5);
    let v1 = rise / (this.contactTime + this.flightTime);
    if (this.flightTime > 0) v1 = (ahead + height - y1) / this.flightTime + (G * this.flightTime) / 2;
    if (height < b.p.y - foot.point.y - 0.05 && this.duck < 0.95) {
      // Getting under something: no bounce, the hips just drop as fast as they can fall.
      this.flightTime = Math.min(this.flightTime, 0.05);
      y1 = foot.point.y + height;
      v1 = -0.3;
    }
    y1 = Math.min(y1, b.p.y + 1.6 * rest + 0.12);
    let ay = this.flightTime > 0 || this.limit === LANDING_FORCE ? this.pushY(b.p.y, b.v.y, y1, v1, rest) : this.vault(b, foot.point.y + height, rise);
    // Never leave the ground faster than this step set out to, however hard the landing pressed.
    const top = clamp(v1 + 0.3, height > b.p.y - foot.point.y + 0.12 ? 1.5 : 0.8, 2.2);
    ay = clamp(Math.min(ay, (top - b.v.y) / DT), -G, this.limit * b.can.power - G);
    this.ay = ay;
    const load = ay + G;
    this.integrate(b, this.drive(b, load, foot.normal, foot.surface, foot.point), ay);

    if (this.trail !== null) {
      const share = 1 - this.t / (0.22 * this.contactTime);
      const back = b.contacts[footLimb(this.trail)];
      if (share <= 0 || !back.active || dist(b.p, back.point) > BODY.leg + 0.1) {
        b.lift(footLimb(this.trail));
        this.trail = null;
        foot.weight = 1;
      } else {
        back.weight = share * 0.5;
        foot.weight = 1 - back.weight;
      }
    } else foot.weight = 1;
    // Folded further than legs can carry: the body goes down.
    if (b.p.y - foot.point.y < BODY.fold - 0.14 && b.v.y < -1) {
      if (b.v.y < -FALL.soft) return this.collapse(b, -b.v.y);
      // Only a foot left behind on something higher, as on stairs: let go of it and take the next hold.
      return this.leave(b);
    }
    return null;
  }

  /**
   * Fits the coming steps to a take-off point the way a runner does: the last strides stretch or shorten a
   * little, and the body sinks before the jump.
   */
  private prepare(b: Body, foot: V3, plantAt: number): void {
    const step = b.speed * (this.contactTime + this.flightTime);
    const left = plantAt - dot(sub(foot, b.p), b.heading);
    if (step < 0.5 || left < 0.3) return;
    const steps = Math.max(1, Math.round(left / step));
    const freedom = b.assist.stride * 2;
    // Anyone can chop a step. Stretching one is limited.
    const fit = clamp(left / (steps * step), 0.5, 1 + freedom);
    this.flightTime = clamp(fit * (this.contactTime + this.flightTime) - this.contactTime, 0.05, 0.25);
    if (steps === 1) this.leg = Math.min(this.leg, 0.93);
  }

  /**
   * A runner sees an edge coming and fits the steps to it long before deciding anything, so that a foot falls just
   * short of it whenever the press comes. Spread over up to five steps it takes less than a tenth of each.
   */
  private regulate(b: Body, foot: V3): void {
    this.fitted = this.lined = false;
    const step = b.speed * (this.contactTime + this.flightTime);
    if (this.flightTime < 0.08 || b.speed < 3.2 || b.wishSpeed < 3 || dot(b.wish, b.heading) < 0.9) return;
    const edge = edgeAhead(b.world, b.p, foot.y, b.heading, step * 5.5);
    if (edge === null) return;
    const left = edge - dot(sub(foot, b.p), b.heading) - 0.1;
    const steps = Math.max(1, Math.round(left / step));
    if (left < step * 0.6) return;
    const fit = clamp(left / (steps * step), 0.88, 1.12);
    this.lined = true;
    this.fitted = steps === 1;
    this.flightTime = clamp(fit * (this.contactTime + this.flightTime) - this.contactTime, 0.06, 0.2);
  }

  /** Walking: the body vaults over a straight leg, highest in the middle of the stance, about 4 cm in all. */
  private vault(b: Body, height: number, rise: number): number {
    const T = Math.max(0.2, this.contactTime);
    const w = (2 * Math.PI) / T;
    const size = 0.02 * clamp01(b.speed / 1.3);
    const y = height + rise * (this.t / T - 0.5) - size * M.cos(w * this.t);
    const v = rise / T + size * w * M.sin(w * this.t);
    const omega = 13;
    return size * w * w * M.cos(w * this.t) + (y - b.p.y) * omega * omega + 2 * omega * (v - b.v.y);
  }

  /** Acceleration that starts a minimum-jerk course to (y1, v1) in `rest` seconds and ends in free fall. */
  private pushY(y: number, v: number, y1: number, v1: number, rest: number): number {
    if (rest < DT * 3) return clamp((v1 - v) / Math.max(rest, DT), -G, 40);
    const T = rest;
    const a0 = this.ay;
    const dp = y1 - y - v * T - 0.5 * a0 * T * T;
    const dv = v1 - v - a0 * T;
    const da = -G * (this.flightTime > 0 ? 1 : 0) - a0;
    const c3 = (10 * dp - 4 * dv * T + 0.5 * da * T * T) / T ** 3;
    const c4 = (-15 * dp + 7 * dv * T - da * T * T) / T ** 4;
    return a0 + 6 * c3 * DT + 12 * c4 * DT * DT;
  }

  /** Horizontal acceleration under vertical load: what the player wants, within strength, friction and leg angle. */
  private drive(b: Body, load: number, normal: V3, surface: number, foot: V3): V3 {
    const vh = v3(b.v.x, 0, b.v.z);
    const v = len(vh);
    const h = v > 0.3 ? mul(vh, 1 / v) : b.wish;
    // Slopes: legs lift the body on the way up and brake it on the way down.
    const climb = -dot(normal, h) / Math.max(0.3, normal.y);
    const grade = climb > 0 ? 1 / (1 + 1.6 * climb) : Math.min(1.08, 1 - 0.25 * climb);
    // Folded legs are slow ones.
    const low = b.input.crouch ? RUN.crouch / RUN.run : lerp(0.42, 1, clamp01((this.duck - 0.55) / 0.35));
    let wish = mul(b.wish, Math.min(b.wishSpeed * grade * low, this.care, b.approach));
    if (b.shaken > 0) wish = mul(wish, 0.6);
    // Hands on the ground do not go with speeding up.
    if (this.palms >= 0) wish = clampLen(wish, Math.max(2, v));
    // Whoever lands to run on lets the run go on. What the fall takes from it is `drag`.
    if ((this.limit === LANDING_FORCE || this.palms >= 0) && b.wishSpeed > 2 && this.care >= v) wish = mul(b.wish, Math.max(len(wish), Math.min(v, b.wishSpeed)));
    if (this.wall && dot(wish, this.wall) < 0) wish = dot(b.wish, this.wall) < SQUARE ? v3() : reject(wish, this.wall);
    if (this.dodge) wish = add(wish, this.dodge);
    const aside = this.aside(b);
    if (this.beam && aside !== 'off') {
      // On something narrow the feet can only push along it. Off-line drift is caught by the ankles.
      const along = dot(wish, this.beam);
      wish = aside === 'wait' ? v3() : mul(this.beam, clamp(along, -3.4, lerp(2.2, 5, b.can.steady)));
      const off = sub(b.p, foot);
      const drift = v3(off.x - this.beam.x * dot(off, this.beam), 0, off.z - this.beam.z * dot(off, this.beam));
      wish = add(wish, mul(drift, -3));
    }
    const want = mul(sub(wish, vh), 1 / 0.22);
    const along = dot(want, h);
    const side = mad(want, h, -along);
    const push = along > 0 ? RUN.accel * b.can.power * Math.max(0.08, 1 - v / (RUN.sprint * 1.08 * b.can.speed)) : RUN.brake;
    const a = add(mul(h, clamp(along, -push, push)), clampLen(side, RUN.corner));
    let k = add(mul(a, 1 / G), mul(h, -this.drag));
    // Friction holds the force inside a cone about the surface normal. Leg geometry allows about 42 degrees.
    const tilt = v3(normal.x / normal.y, 0, normal.z / normal.y);
    k = add(tilt, clampLen(sub(k, tilt), surfaceProps(surface).sole));
    // A hard landing goes almost straight down the leg; only a light one can lean far.
    return mul(clampLen(k, load > 45 ? 0.55 : 0.95), load);
  }

  private integrate(b: Body, ah: V3, ay: number): void {
    const a = add(v3(ah.x, ay, ah.z), this.brace.hold(b));
    b.force = v3(a.x, a.y + G, a.z);
    const delta = add(mul(b.v, DT), mul(a, 0.5 * DT * DT));
    b.v = mad(b.v, a, DT);
    const hit = b.move(delta);
    if (hit && hit.normal.y < 0.6 && hit.speed > 1.6) {
      b.emit({ type: 'bump', tick: b.tick, point: hit.point, normal: hit.normal, surface: hit.surface, speed: hit.speed });
      if (hit.speed > 4) {
        b.shaken = Math.max(b.shaken, 0.45);
        b.emit({ type: 'stumble', tick: b.tick, cause: 'clip', severity: clamp01(hit.speed / 8) });
      }
    }
  }

  /** Height of the ground where the next foot will land, or this one's when there is none. */
  private groundAhead(b: Body, foot: V3): number {
    if ((b.tick & 3) !== 0 && this.aheadY !== null) return this.aheadY;
    const time = this.contactTime - this.t + this.flightTime * 0.8;
    const x = b.p.x + b.v.x * time;
    const z = b.p.z + b.v.z * time;
    const hit = footAt(b.world, x, z, foot.y + STEP + 0.12, foot.y - 1.1);
    this.nextGround = hit !== null;
    this.aheadY = hit ? hit.point.y : foot.y;
    return this.aheadY;
  }
  private aheadY: number | null = null;

  private toeOff(b: Body): ModeRun | null {
    this.aheadY = null;
    if (this.flightTime > 0) {
      b.lift('leftFoot');
      b.lift('rightFoot');
      this.trail = null;
      this.phase = 'flight';
      this.t = 0;
      this.airTime = 0;
      b.apex = b.p.y;
      return this.flight(b);
    }
    // Walking: the other foot comes down while this one still carries.
    const next = this.footfall(b, other(this.foot), BODY.leg + 0.12);
    if (!next) {
      // Slow enough to stop at the edge: stay on this foot and bring the other one beside it.
      if (b.speed < 1.1 && this.care < 0.5) {
        this.halt(b);
        return this.stand(b);
      }
      return this.leave(b);
    }
    this.trail = this.foot;
    return this.land(b, other(this.foot), next, 0);
  }

  /** Brings the free foot beside the planted one and stands there. */
  private halt(b: Body): void {
    const here = b.contacts[footLimb(this.foot)];
    const free = other(this.foot);
    const limb = footLimb(free);
    if (!b.contacts[limb].active) {
      let spot: Foothold = here;
      for (const w of [0.2, 0.12, 0.05]) {
        const s = mad(here.point, yawRight(b.yaw), sideOf(free) * w);
        const hold = footAt(b.world, s.x, s.z, here.point.y + 0.25, here.point.y - 0.25);
        if (hold) {
          spot = hold;
          break;
        }
      }
      b.touch(limb, spot.point, spot.normal, spot.surface, 0.5);
    }
    this.phase = 'stand';
    this.trail = null;
    this.t = 0;
    this.care = 0;
  }

  private leave(b: Body): null {
    b.liftAll();
    this.phase = 'flight';
    this.trail = null;
    this.beam = null;
    this.t = 0;
    this.airTime = 0;
    b.apex = b.p.y;
    return null;
  }

  // Flight -----------------------------------------------------------------------------------------------------

  private flight(b: Body): ModeRun | null {
    this.airTime += DT;
    b.force = this.brace.hold(b);
    const air = this.launched || this.airTime > 0.15 ? b.assist.air : 0.2;
    const want = clampLen(sub(mul(b.wish, Math.max(b.wishSpeed, 0)), v3(b.v.x, 0, b.v.z)), 1);
    const a = b.wishSpeed > 0 && !this.aim ? add(mul(want, air), b.force) : b.force;
    const delta = add(mul(b.v, DT), v3(0.5 * a.x * DT * DT, -0.5 * G * DT * DT, 0.5 * a.z * DT * DT));
    b.v = add(b.v, v3(a.x * DT, -G * DT, a.z * DT));
    const hit = b.move(delta);
    b.apex = Math.max(b.apex, b.p.y);
    // Wedged in a crack with the feet on nothing: brace against the sides and work the way out.
    if (dist(this.mark, b.p) > 0.06) {
      this.mark = b.p;
      this.wedged = 0;
    } else this.wedged += DT;
    if (this.wedged === 0 && (b.low || b.thin) && b.fits(b.p, false, 0.9)) b.low = b.thin = false;
    // The top of a hop beside a wall also stands still, but not for this long.
    if (this.wedged > 0.34 && len(b.v) < 1.5) {
      // Fold up and turn sideways: a crack that holds the shoulders may let the body through.
      b.low = b.thin = true;
      b.v = b.wishSpeed > 0 ? add(mul(b.wish, 1.1), v3(0, 1.7, 0)) : v3();
      b.apex = b.p.y;
      if (b.tick % 12 === 0) b.emit({ type: 'scrape', tick: b.tick, part: 'body', point: b.p, surface: b.surface, speed: 1 });
    }
    if (hit && hit.normal.y < 0.6) {
      this.aim = null;
      if (hit.speed > 1.2) b.emit({ type: 'bump', tick: b.tick, point: hit.point, normal: hit.normal, surface: hit.surface, speed: hit.speed });
    }

    const next = act.inFlight(b, { airTime: this.airTime, foot: this.foot, launched: this.launched, grounded: this.nextGround });
    if (next) return next;

    const foot = other(this.foot);
    const reach = this.legReach(b);
    const hold = this.aim ? this.aimed(b) : this.footfall(b, foot, reach);
    if (hold) return this.land(b, foot, hold, Math.max(0, -dot(b.v, hold.normal)));
    // Too low for the feet to get under the body: with speed left it slides, without it is lying there and gets up.
    if (this.airTime > 0.3 && Math.abs(b.v.y) < 0.5 && b.tick % 6 === 0) {
      const floor = footAt(b.world, b.p.x, b.p.z, b.p.y - 0.02, b.p.y - 0.55);
      if (floor) return b.speed > 1.5 ? new Slide(this.foot) : new Down(0, floor.point.y);
    }
    if ((this.launched || this.airTime > 0.22) && !this.aim) this.foresee(b);
    if (b.p.y < -200) b.dead = true;
    return null;
  }

  private legReach(b: Body, rise = b.v.y): number {
    // While rising, only ground that comes up to meet the foot ends a stride.
    if (rise > 0.05) return BODY.stand * 0.86;
    const running = !this.launched && this.airTime < 0.22;
    // Somebody who wants to jump gets the foot down early, unless it is on its way to the right place.
    if (running && b.jumpPressed && b.plantAt === null && !this.fitted) return BODY.stand * 1.05;
    return running ? BODY.stand * Math.min(1, this.leg + 0.02) : LAND_LEG;
  }

  private aimed(b: Body): Foothold | null {
    const aim = this.aim as Aim;
    aim.ticks--;
    const limb = footLimb(other(this.foot));
    b.plan(limb, aim.point, aim.normal, aim.surface, aim.ticks * DT);
    if (aim.stick || b.speed < 2.5) this.beside(b, aim, aim.ticks * DT);
    const high = b.p.y - aim.point.y;
    if (b.v.y < 0.5 && high <= LAND_LEG + 0.012 && Math.sqrt((b.p.x - aim.point.x) ** 2 + (b.p.z - aim.point.z) ** 2) < 0.75) return aim;
    if (aim.ticks < -4) this.aim = null;
    return null;
  }

  private below: { point: V3; normal: V3; surface: number; at: number } | null = null;
  /** While falling freely, tells the presentation where the feet will meet the ground. */
  private foresee(b: Body): void {
    if (b.tick % 6 === 0 || !this.below) {
      const arc = fly(b.world, b.p, b.v, 1.2, 0.08);
      this.below = arc.kind === 'land' ? { ...arc, at: b.tick + Math.round(arc.time / DT) } : null;
    }
    if (!this.below) return;
    const eta = (this.below.at - b.tick) * DT;
    b.plan(footLimb(other(this.foot)), this.below.point, this.below.normal, this.below.surface, eta);
    if (b.speed < 2.5) this.beside(b, this.below, eta);
  }

  /** The second foot of a landing on both, where `land` is going to put it. */
  private beside(b: Body, first: Foothold, eta: number): void {
    const spot = mad(first.point, yawRight(b.yaw), sideOf(this.foot) * 0.22);
    b.plan(footLimb(this.foot), spot, first.normal, first.surface, eta);
  }

  /** Thinner than a sole along the way: the railing of a landing, which nobody steps onto in passing. */
  private isRail(b: Body, at: V3): boolean {
    const way = b.speed > 0.5 ? b.heading : b.wish;
    return [-0.07, 0.07].every((s) => !b.world.raycast({ x: at.x + way.x * s, y: at.y + 0.1, z: at.z + way.z * s }, { x: 0, y: -1, z: 0 }, 0.3));
  }

  /**
   * Foothold for the swinging foot, or null while nothing is in reach. The foot goes where the step needs it
   * for the push to come, and searches around that spot when it is not solid.
   */
  private findFoot(b: Body, foot: 0 | 1, reach: number, p: V3 = b.p): Foothold | null {
    if (p === b.p && b.v.y > 1.2) return null;
    const v = b.speed;
    const pace = gait(v);
    const wish = mul(b.wish, Math.min(b.wishSpeed, this.care));
    // Place the foot for the push that will really come: a sprinter at top speed hardly accelerates any more.
    const change = mul(sub(wish, v3(b.v.x, 0, b.v.z)), 1 / 0.22);
    const speeding = dot(change, b.heading) > 0;
    const accel = clampLen(change, speeding ? RUN.accel * Math.max(0.05, 1 - v / (RUN.sprint * 1.08)) : RUN.brake);
    let lead = add(mul(v3(b.v.x, 0, b.v.z), pace.contact / 2), mul(accel, -BODY.stand / G));
    // The hip rides too low at speed for the leg to touch down further ahead than this.
    lead = clampLen(lead, 0.49);
    const right = yawRight(v > 0.5 ? yawOf(b.heading) : b.yaw);
    const spread = this.beam ? 0.015 : lerp(0.11, 0.035, clamp01(v / 5)) + 0.13 * this.wobble;
    // Cheap early out: nothing solid anywhere near the soles yet.
    const top = p.y - BODY.fold + 0.08;
    let steep: Foothold | null = null;
    for (const s of [1, 0.6, 0.2, -0.3]) {
      for (const w of [spread, spread - 0.09, spread + 0.1]) {
        const x = p.x + lead.x * s + right.x * sideOf(foot) * w;
        const z = p.z + lead.z * s + right.z * sideOf(foot) * w;
        const hold = footAt(b.world, x, z, top, p.y - reach);
        if (!hold || hold.normal.y < 0.6) continue;
        // The leg must be able to swing there: no wall between hip and foot.
        const knee = { x: hold.point.x, y: hold.point.y + 0.2, z: hold.point.z };
        if (!b.world.clear({ x: p.x, y: Math.max(knee.y, p.y - 0.3), z: p.z }, knee)) continue;
        if (!this.launched && !this.aim && !this.beam && this.isRail(b, hold.point)) continue;
        if (hold.normal.y > 0.8) return hold;
        // Too steep to stand on, like the coved strip at the foot of a wall: only where there is nothing flatter beside it.
        steep ??= spanned(b, hold);
      }
      if (v < 0.4) break;
    }
    return steep;
  }

  // Landing ----------------------------------------------------------------------------------------------------

  private land(b: Body, foot: 0 | 1, hold: Foothold, impact: number): ModeRun | null {
    const limb = footLimb(foot);
    const aim = this.aim;
    const airborne = this.launched || this.airTime > 0.25 || impact > FALL.soft;
    const drop = b.apex - b.p.y;
    b.lift(limb);
    b.touch(limb, hold.point, hold.normal, hold.surface, 1);
    // Slow on something narrow, the chest may point anywhere. The way it runs is still known.
    this.support(b, hold, yawOf(this.beam && b.speed < 0.8 ? this.beam : b.heading));

    // In the air a crouch can only mean the roll, however early it was pressed.
    const roll = wantsRoll(b) || (b.assist.hold && b.crouchPressAge < this.airTime);
    if (impact >= FALL.legs * lerp(0.8, 1, b.condition) || (impact > 2.6 && roll)) {
      const willing = roll || (b.assist.auto && impact < FALL.roll);
      if (willing && impact < FALL.roll) {
        const rolling = rollFrom(b, hold, impact);
        if (rolling) {
          this.report(b, 'rolled', hold, impact, drop);
          b.step(foot, 'land', 3);
          return rolling;
        }
      }
      if (impact >= FALL.knock * lerp(0.8, 1, b.condition)) return this.collapse(b, impact, drop);
    }

    this.beginStance(b, foot);
    const v = b.speed;
    if (impact > 1.2 && airborne) {
      // Absorb: fold as far as the impact needs, for as long as the planted foot stays under the body.
      const depth = Math.min(BODY.stand * 0.42, (impact * impact) / (2 * 18));
      const stop = (2 * depth) / impact;
      const under = v > 0.5 ? 1.05 / v : 1;
      const both = (aim?.stick ?? false) || v < 2.5;
      const palms = impact > FALL.hands;
      this.contactTime = clamp(stop * (both ? 2.1 : 1.7), 0.12, Math.max(0.14, under));
      const finished = clamp01(this.contactTime / (stop * 1.7));
      this.leg = palms ? 0.52 : clamp(1 - (depth / BODY.stand) * (1.25 - finished), 0.62, 1);
      this.flightTime = b.wishSpeed > 2 && !both && !palms ? Math.max(0.06, this.flightTime * 0.7) : 0;
      this.limit = LANDING_FORCE;
      this.ay = -G;
      const hard = clamp01((impact - FALL.soft) / (FALL.legs - FALL.soft));
      // The deeper the fall the more of the run goes into the ground, without a step anywhere.
      const loss = 0.04 + 0.2 * hard + 0.3 * clamp01((impact - FALL.hands) / (FALL.knock - FALL.hands));
      this.drag = (loss * v) / (impact + G * this.contactTime);
      if (both) {
        const spot = mad(hold.point, yawRight(b.yaw), sideOf(other(foot)) * 0.22);
        const second = footAt(b.world, spot.x, spot.z, hold.point.y + 0.3, hold.point.y - 0.25);
        if (second && b.world.clear({ ...hold.point, y: hold.point.y + 0.2 }, { ...second.point, y: second.point.y + 0.2 })) {
          b.lift(footLimb(other(foot)));
          b.touch(footLimb(other(foot)), second.point, second.normal, second.surface, 0.5);
          this.trail = other(foot);
        }
      }
      this.report(b, impact >= FALL.legs * lerp(0.8, 1, b.condition) ? 'hard' : impact > FALL.soft ? 'absorbed' : 'soft', hold, impact, drop);
      b.step(foot, 'land', (impact / stop / G + 1) * (both ? 0.8 : 1.5));
      if (hard > 0.75) b.shaken = 0.35;
      if (palms) this.palms = 0;
      // Landing across the direction of travel, on the very edge or hard takes a step or two to sort out.
      const across = v > 1.5 && b.wishSpeed > 0 ? Math.max(0, 0.8 - dot(b.heading, b.wish)) : 0;
      const slip = b.technique && b.tick - b.technique.tick < 240 ? Math.max(0, 0.55 - b.technique.quality) : 0;
      this.wobble = v > 1.5 ? clamp01(Math.max(0, hard - 0.4) * 1.3 + across * 1.2 + slip * 1.5) : 0;
      if (this.wobble > 0.35) b.emit({ type: 'stumble', tick: b.tick, cause: 'landing', severity: 0.4 * this.wobble });
      if (b.verb === 'precision' || b.verb === 'jump' || b.verb === 'stride' || b.verb === 'drop' || b.verb === 'fall') b.act('land');
    } else {
      // A bent leg straightens over several steps, a little faster while climbing.
      const bent = (b.p.y - hold.point.y) / BODY.stand;
      this.leg = clamp(bent + (this.palms >= 0 ? -0.13 : hold.point.y > this.lastY + 0.1 ? 0.16 : bent < 0.65 ? 0.4 : 0.22), this.palms >= 0 ? 0.47 : 0.55, 1);
      this.ay = clamp(this.ay, -G, 0);
      // Nobody hops off the ground with both hands on it.
      if (this.palms >= 0) this.flightTime = 0;
      const cycle = this.contactTime + this.flightTime;
      b.step(foot, 'step', this.flightTime > 0 ? (cycle / this.contactTime) * 1.45 : 1.15);
    }
    if (airborne && b.wishSpeed > 0) {
      const top = topOf(b.world, hold.point, b.wish);
      if (top.depth < 2 && top.fall > 1.5) b.heed();
    }
    if (this.beam) {
      // Every step on a narrow support throws the body a little to one side, more at speed and when hurt.
      const width = clamp01(1 - b.supportWidth / 0.35);
      b.sway += b.rng.range(-1, 1) * (0.1 + 0.3 * width) * (0.7 + b.speed * 0.22) * (1.6 - b.can.steady) * (1 - b.assist.balance * 0.8);
    }
    this.lastY = hold.point.y;
    this.aim = null;
    b.apex = b.p.y;
    this.regulate(b, hold.point);
    this.watchOut(b);
    return null;
  }

  private report(b: Body, result: LandingClass, hold: Foothold, impact: number, drop: number): void {
    b.landed = { tick: b.tick, impact };
    b.emit({ type: 'landing', tick: b.tick, result, point: { ...hold.point }, surface: hold.surface, impact, drop: Math.max(0, drop), speed: b.speed });
  }

  private collapse(b: Body, impact: number, drop = b.apex - b.p.y): ModeRun {
    const feet = [b.contacts.leftFoot, b.contacts.rightFoot].find((c) => c.active);
    const hold = feet ?? { point: v3(b.p.x, b.p.y - 0.5, b.p.z), normal: UP, surface: b.surface };
    const fatal = impact >= FALL.fatal;
    this.report(b, fatal ? 'fatal' : 'hard', hold, impact, drop);
    b.dead ||= fatal;
    const back = b.speed < 1.4 || dot(b.v, b.facing) < 0;
    return new Down(clamp01((impact - 5) / 8), hold.point.y, back, b.rng.next() < 0.5 ? -1 : 1);
  }

  /** Records what the player stands on and whether it is narrow enough to need balance. */
  private support(b: Body, hold: Foothold, yaw: number): void {
    b.surface = hold.surface;
    b.normal = { ...hold.normal };
    const side = yawRight(yaw);
    b.supportWidth = supportWidth(b.world, hold.point, side);
    if (b.supportWidth >= 0.35) {
      this.beam = null;
      return;
    }
    // Find which way the narrow thing runs, near the direction of travel.
    let best = -1;
    let axis: V3 | null = null;
    const f = cross(UP, side);
    for (let i = -6; i <= 6; i++) {
      const angle = i * 0.13;
      const d = add(mul(f, M.cos(angle)), mul(side, M.sin(angle)));
      let n = 0;
      for (const s of [-0.6, -0.35, 0.35, 0.6, 0.9, 1.2]) {
        const o = mad(hold.point, d, s);
        if (b.world.raycast({ x: o.x, y: o.y + 0.15, z: o.z }, v3(0, -1, 0), 0.4)) n++;
      }
      const score = n - Math.abs(i) * 0.02;
      if (n >= 3 && score > best) {
        best = score;
        axis = d;
      }
    }
    this.beam = axis ? norm(axis) : null;
  }

  /** Reflexes every sighted person has: slow down for a wall, a flight of stairs or, when careful, for a drop. */
  private watchOut(b: Body): void {
    this.care = Infinity;
    this.climb = 0;
    this.wall = null;
    this.dodge = null;
    if (b.wishSpeed === 0) return;
    const v = b.speed;
    // Brakes only work with a foot down, so count off the ground covered in the air before the next one.
    const glide = v * 0.14;
    const range = Math.min(4.5, (v * v) / (2 * 6.6) + 0.9 + glide);
    const ground = b.contacts[footLimb(this.foot)].active ? b.contacts[footLimb(this.foot)].point.y : b.p.y - BODY.stand;
    const ahead = lookAhead(b.world, b.p, ground, b.wish, range);
    // Legs lift a body by about two metres a second. On stairs that, not the friction, sets the pace.
    const { ground: profile } = ahead;
    for (let i = 0; i + 6 < profile.length; i++) {
      const slope = (profile[i + 6]! - profile[i]!) / (6 * PROFILE_STEP);
      if (slope < 0.28) continue;
      const near = Math.max(0, i * PROFILE_STEP - 0.3);
      if (near < 0.5) this.climb = Math.max(this.climb, slope);
      this.care = Math.min(this.care, Math.sqrt((2.2 / slope) ** 2 + 2 * 6.6 * near));
    }
    if (ahead.obstacle && ahead.obstacle.under < 1.12 && dot(ahead.obstacle.out, b.wish) < -0.55 && b.plantAt === null) {
      this.dodge = sidestep(b, ahead.obstacle.dist);
      if (this.dodge) return this.brink(b, ahead, ground, range, glide);
      const left = ahead.obstacle.dist - 0.42 - glide;
      // Face to face with a wall there is nothing to walk to. At an angle the body slips along it.
      // Close to it only the part of the wish that leads along the wall is left: the body turns and slips by.
      if (left < 0.12) this.wall = ahead.obstacle.out;
      else this.care = Math.min(this.care, brake(left) / Math.max(0.3, -dot(ahead.obstacle.out, b.wish)));
      // Something to pass over or under is what a sprinter runs at. Braking for it early would spoil the pass.
      const way = ahead.obstacle.height < 2.5 || ahead.obstacle.under > 0.62;
      if (b.input.sprint && way && left > 0.7) this.care = Math.max(this.care, Math.min(v, 5.8));
    }
    this.brink(b, ahead, ground, range, glide);
  }

  /** Slows down for a drop where the player walks, or has not seen it yet. */
  private brink(b: Body, ahead: Ahead, ground: number, range: number, glide: number): void {
    const careful = b.assist.edges && !b.input.sprint && !b.jumpPressed && !b.input.crouch;
    if ((!careful && !b.heeds) || b.plantAt !== null) return;
    // Somebody sliding along a wall does not go where they push.
    const { edge, drop } = b.speed > 0.3 && dot(b.heading, b.wish) < 0.85 ? lookAhead(b.world, b.p, ground, b.heading, range) : ahead;
    // A jog off something chest high is part of the way. What hurts is worth stopping for.
    if (edge === null || drop <= 1.5) return;
    this.care = Math.min(this.care, brake(edge - 0.28 - glide));
    if (this.care < 0.35) this.care = 0;
  }

  // Decisions --------------------------------------------------------------------------------------------------

  private tryAction(b: Body, jump: boolean, fresh: number): ModeRun | null {
    const from: Launch = { foot: this.foot, fresh, standing: this.phase === 'stand' || b.speed < 1, nextGround: this.nextGround, contactTime: this.contactTime, fitted: this.fitted };
    return act.onGround(b, from, jump);
  }

  // Presentation -----------------------------------------------------------------------------------------------

  private posture(b: Body): void {
    this.reachDown(b);
    const edgy = this.phase === 'stand' && b.supportWidth < 0.5 ? 0.45 : 0;
    b.arms.to(Math.max(this.wobble > 0 ? 0.45 + 0.55 * this.wobble : 0, this.beam ? 0.6 + 0.4 * Math.abs(b.sway) : 0, this.mode === 'air' ? 0.5 : 0, edgy));
    const v = b.speed;
    const f = b.facing;
    const r = yawRight(b.yaw);
    const load = Math.max(G, b.force.y);
    const fwd = dot(b.force, f) / load;
    const lat = dot(b.force, r) / load;
    const air = this.mode === 'air';
    const crouch = this.phase === 'flight' ? 0 : b.input.crouch ? 0.45 : (1 - this.duck) * 1.3;
    const down = this.palms >= 0 && this.palms < 0.33;
    if (down) b.pitch.to(1.38, 30);
    // Falling deep, the body folds at the hips before the feet touch.
    else b.pitch.to(air ? 0.16 + 0.6 * clamp01((-b.v.y - 3.8) / 2) : clamp(0.03 + v * 0.013 + fwd * 0.5 + crouch + (1 - this.leg) * 0.9, -0.3, 0.9));
    b.roll.to(air ? 0 : clamp(lat * 0.55, -0.4, 0.4) + b.sway * 0.35);
    const foot = b.contacts[footLimb(this.foot)];
    if (this.phase !== 'flight') b.stature.to(clamp((b.p.y - foot.point.y) / BODY.stand, 0.4, 1.05));
    else b.stature.to(air ? 0.86 : 1);
    const swayWidth = this.phase === 'stance' ? sideOf(this.foot) * lerp(0.04, 0.024, clamp01(v / 7)) : 0;
    b.sideways.to(v > 0.3 ? swayWidth : 0);
    const step = Math.max(0.05, this.contactTime + this.flightTime);
    const part = (this.phase === 'flight' ? this.contactTime + this.t : this.t) / step;
    // Counted from the middle of the left stance, as the motion standard does.
    const middle = this.contactTime / step / 2;
    b.phase = this.phase === 'stand' ? 0 : ((clamp(part, 0, 0.999) - middle) * 0.5 + (this.foot === 1 ? 0.5 : 0) + 1) % 1;
    b.cadence = this.phase === 'stand' ? 0 : 1 / step;
    // The chest follows the view when standing or moving slowly and settles between view and travel at speed.
    const target = b.look;
    b.face(yawOf(v > 1 && dot(b.heading, target) > 0.2 ? add(mul(b.heading, 0.5), mul(target, 0.5)) : target));
  }

  /** After a deep drop both palms slap down in front of the feet 170 ms later and push off again. */
  private reachDown(b: Body): void {
    if (this.palms < 0) return;
    this.palms += DT;
    const { palms } = this;
    const foot = b.contacts[footLimb(this.foot)];
    for (const [limb, s] of [['leftHand', -1], ['rightHand', 1]] as const) {
      const c = b.contacts[limb];
      if (palms > SLAP.until || this.phase === 'flight' || (c.active && dist(c.point, b.shoulder(s)) > BODY.arm + 0.05)) {
        // Down once. A palm that has left does not slap again.
        if (c.active) this.palms = SLAP.until + 0.01;
        b.lift(limb);
        continue;
      }
      if (c.active) continue;
      // As far ahead of the shoulder as the arm reaches at this height, since the body travels on over the palm.
      const wait = Math.max(0, SLAP.at - palms);
      const shoulder = mad(b.shoulder(s), v3(b.v.x, 0, b.v.z), wait);
      const high = wait > 0 ? 0.62 : Math.min(BODY.arm - 0.03, shoulder.y - (foot.active ? foot.point.y : b.p.y - 0.6));
      const at = mad(shoulder, b.facing, Math.sqrt((BODY.arm - 0.02) ** 2 - high * high));
      const spot = footAt(b.world, at.x, at.z, b.p.y, b.p.y - 1);
      if (!spot) continue;
      if (wait > 0 || (palms < SLAP.at + 0.1 && dist(spot.point, shoulder) >= BODY.arm)) b.plan(limb, spot.point, spot.normal, spot.surface, wait);
      else if (dist(spot.point, shoulder) < BODY.arm) {
        b.touch(limb, spot.point, spot.normal, spot.surface, 0.2);
        b.handEvent(limb, 'slap', 1.2);
      }
    }
    if (palms > SLAP.until + 0.03) {
      // Up out of the crouch with this very step.
      this.palms = -1;
      this.leg = Math.max(this.leg, 0.82);
    }
  }

  private name(b: Body): void {
    if (this.mode === 'air') {
      if (!this.launched || b.verb === 'land') b.act(b.apex - b.p.y > 1.6 ? 'fall' : 'drop');
      else if (b.apex - b.p.y > 2.4) b.act('fall');
      return;
    }
    if (this.phase === 'flight') return;
    if (b.verb === 'land' && this.phase === 'stance' && this.limit === LANDING_FORCE) return;
    const v = lenH(b.v);
    if (this.beam) b.act('balance');
    else if (b.shaken > 0) b.act('stumble');
    else if (b.input.crouch || this.duck < 0.8) b.act('crouch');
    else if (v < 0.35) b.act('stand');
    else if (v < 2.3) b.act('walk');
    else b.act(v < 5.6 ? 'run' : 'sprint');
  }
}

/** Half a step aside, as anybody does for a pole without thinking, when that is all it takes to pass. */
function sidestep(b: Body, away: number): V3 | null {
  const slow = b.speed < 2;
  if (b.assist.aim < 0.1 || b.jumpWanted || (away < 0.2 && !slow)) return null;
  const right = yawRight(yawOf(b.wish));
  const ahead = mul(b.wish, away + 0.6);
  const free = (off: number): boolean => {
    const at = mad(b.p, right, off);
    return b.world.clear(b.p, at) && !b.world.sweep({ ...at, y: at.y - 0.3 }, { ...at, y: at.y + 0.45 }, 0.25, ahead);
  };
  // The nearer side first: the smaller the step, the less anybody notices.
  for (const off of [0.2, -0.2, 0.42, -0.42]) if (free(off)) return mul(right, slow ? Math.sign(off) * 1.3 : clamp((off * b.speed) / Math.max(0.4, away - 0.9), -2.6, 2.6));
  return null;
}

/** How upright a body can be here and a stride ahead, as a share of standing height: 1 in the open, about 0.55 at its lowest walk. */
export function headroom(b: Body): number {
  const foot = Math.max(b.contacts.leftFoot.active ? b.contacts.leftFoot.point.y : -Infinity, b.contacts.rightFoot.active ? b.contacts.rightFoot.point.y : -Infinity);
  if (foot === -Infinity) return 1;
  const dir = b.wishSpeed > 0 && b.speed < 1 ? b.wish : b.heading;
  let share = 1;
  let done = 0;
  const at = { x: b.p.x, y: foot + 0.66, z: b.p.z };
  for (const ahead of [0, 0.3, 0.3 + b.speed * 0.2, 0.3 + b.speed * 0.4, 0.3 + b.speed * 0.6]) {
    // Something at hip height is in the way, not overhead.
    if (ahead > done && b.world.sweep(at, at, 0.18, mul(dir, ahead - done))) break;
    at.x += dir.x * (ahead - done);
    at.z += dir.z * (ahead - done);
    done = ahead;
    const hit = b.world.sweep(at, at, 0.16, v3(0, 1.1, 0));
    if (!hit || hit.normal.y > -0.5) continue;
    const fits = (hit.point.y - foot - 0.33) / (BODY.stand + 0.48);
    // Too low to walk under: a rail or a slot, something for a slide or a vault.
    if (fits < 0.55 && ahead > 0) break;
    share = Math.min(share, fits);
  }
  return clamp(share, 0.55, 1);
}

/** A roll is asked for by pressing crouch shortly before the impact. With a hold assist, holding it until just before is enough. */
export const wantsRoll = (b: Body): boolean => b.crouchPressAge < 0.45 || (b.assist.hold && b.crouchFree < 0.3);
