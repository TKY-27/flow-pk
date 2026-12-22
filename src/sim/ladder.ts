import { act } from './actions';
import type { Body, ModeRun } from './body';
import { catchNow, HANG_OUT, overLedge } from './climb';
import { DT, type Limb, type Mode } from './contract';
import { Follow } from './follow';
import { harms } from './launch';
import { push, segEnd } from './path';
import { fly, type LadderHold, ledgeInFront } from './perceive';
import { Regrip } from './regrip';
import { Stride } from './stride';
import { BODY, G } from './tuning';
import { passable } from './vault';
import { add, clamp, clampLen, dist, dot, mad, mul, norm, sub, v3, yawOf, type V3 } from './vec';

/** Seconds a hand or foot takes from one rung to the next. */
const REACH = 0.23;

/** Climbing rungs. Hands and feet hold real rungs and move one at a time. */
export class Ladder implements ModeRun {
  readonly mode: Mode = 'ladder';
  private t = 0;
  /** Height of the centre of mass being climbed to. */
  private y: number;
  private side: -1 | 1 = 1;
  private readonly moves = new Regrip();

  constructor(
    b: Body,
    private readonly hold: LadderHold,
  ) {
    b.act(hold.pipe ? 'pipe' : 'ladder');
    this.y = b.p.y;
    this.regrip(b, -1);
    this.regrip(b, 1);
    this.within(b);
  }

  /** A foot that the leg does not reach yet hangs free, and so does a hand that was left behind. */
  private within(b: Body): void {
    for (const limb of ['leftHand', 'rightHand'] as const) if (b.contacts[limb].active && dist(b.contacts[limb].point, b.p) > BODY.reach + 0.12) b.lift(limb);
    for (const limb of ['leftFoot', 'rightFoot'] as const) if (b.contacts[limb].active && dist(b.contacts[limb].point, b.p) > BODY.leg + 0.12) b.lift(limb);
  }

  private rung(y: number): V3 {
    return this.hold.rungs.reduce((a, r) => (Math.abs(r.y - y) < Math.abs(a.y - y) ? r : a));
  }

  /** Moves the hand and the opposite foot of one side to the rungs that suit the present height. */
  private regrip(b: Body, side: -1 | 1, climb = 0): void {
    const { hold } = this;
    const time = climb === 0 ? 0 : REACH;
    // Where the body will be when they arrive.
    const y = b.p.y + climb * time;
    const go = (limb: Limb, point: V3, normal: V3, surface: number, weight: number): void => {
      if (time > 0) return this.moves.send(b, { limb, point, normal, surface }, weight, time);
      b.lift(limb);
      b.touch(limb, point, normal, surface, weight);
      this.sound(b, limb);
    };
    const reach = hold.pipe ? 0 : Math.min(0.17, hold.width / 2 - 0.05);
    const hand = side < 0 ? 'leftHand' : 'rightHand';
    const foot = side < 0 ? 'rightFoot' : 'leftFoot';
    const h = mad(this.rung(y + 0.62 + side * 0.1), hold.side, side * reach);
    const f = mad(this.rung(y - 0.72 + side * 0.1), hold.side, -side * reach * 0.7);
    if (h.y > y - 0.2) go(hand, h, hold.out, hold.surface, 0.2);
    const wall = hold.pipe ? b.world.raycast(mad(mad({ ...f, y: y - 0.62 + side * 0.12 }, hold.side, -side * 0.15), hold.out, 0.3), mul(hold.out, -1), 0.6) : null;
    if (wall) go(foot, wall.point, wall.face, wall.surface, 0.4);
    else if (f.y < y - 0.35) go(foot, f, v3(0, 1, 0), hold.surface, 0.6);
    else b.lift(foot);
  }

  private sound(b: Body, limb: Limb): void {
    if (limb === 'leftHand' || limb === 'rightHand') b.handEvent(limb, 'grab', 0.4);
    else b.step(limb === 'leftFoot' ? 0 : 1, this.hold.pipe ? 'wall' : 'rung', this.hold.pipe ? 0.8 : 1);
  }

  private leave(b: Body, launched: boolean): ModeRun {
    b.liftAll();
    b.noGrab = 40;
    b.act('drop');
    return new Stride('flight', { launched });
  }

  tick(b: Body): ModeRun | null {
    this.t += DT;
    const { hold } = this;
    const bottom = (hold.rungs[0] as V3).y;
    const top = (hold.rungs[hold.rungs.length - 1] as V3).y;
    const inward = mul(hold.out, -1);
    // Towards the ladder is up, away is down; looking down swaps nothing, so it stays predictable.
    const want = b.wishSpeed > 0 ? dot(b.wish, inward) : 0;
    const pace = (hold.pipe ? (b.input.sprint ? 1.15 : 0.8) : b.input.sprint ? 2.1 : 1.35) * b.can.power;
    const climb = Math.abs(want) > 0.3 ? Math.sign(want) * pace : 0;
    // Caught from below its first rung, the climber pulls up to it at a climber's pace.
    this.y += clamp(clamp(this.y + climb * DT, bottom + 0.7, top + 0.35) - this.y, -2.1 * DT, 2.1 * DT);
    const rail = this.rung(b.p.y);
    const target = { ...mad(rail, hold.out, HANG_OUT + 0.02), y: this.y };
    const a = clampLen(add(mul(sub(target, b.p), 120), mul(sub(v3(0, climb, 0), b.v), 20)), 28);
    b.force = v3(a.x, a.y + G, a.z);
    b.v = mad(b.v, a, DT);
    b.move(mul(b.v, DT));
    b.apex = b.p.y;

    for (const limb of this.moves.tick(b)) this.sound(b, limb);
    // One side reaches on when its hand is left too low or too high.
    const c = b.contacts[this.side < 0 ? 'leftHand' : 'rightHand'];
    const off = c.active ? c.point.y - b.p.y : 0;
    if (!this.moves.busy() && (off < 0.42 || off > 0.88)) {
      this.regrip(b, this.side, climb);
      this.side = this.side === 1 ? -1 : 1;
    }
    this.within(b);

    if (b.input.jump && b.jumpPressed && this.t > 0.1) {
      const kick = act.kickOff(b, hold.out, 0);
      if (kick) return kick;
      // Nothing to kick against: a leap off the rungs, the way the player looks or back, wherever that is no fall.
      for (const way of [b.look, hold.out]) {
        const v = v3(way.x * 2.2, 2.2 * b.can.power, way.z * 2.2);
        const off = push('legs', { p: b.p, v: b.v }, { p: mad(b.p, v, 0.09), v }, 0.18, v3(a.x, a.y, a.z));
        const arc = fly(b.world, segEnd(off).p, v, 2.4);
        if (arc.kind !== 'land' || harms(b, arc) || !passable(b, [off], 0.13)) continue;
        b.takeJump();
        const pose = { pitch: b.pitch.value, roll: 0, stature: 0.85 };
        return new Follow(b, { verb: 'jump', segments: [off], contacts: [], poses: [{ t: 0, ...pose }, { t: 0.18, ...pose, stature: 1 }], exit: 'air', quality: 1, error: 0, yaw: yawOf(way), then: (body) => this.leave(body, true) });
      }
    }
    // Off at the top, or at any floor on the way that the climber is looking at.
    if (climb > 0 && b.tick % 4 === 0 && (this.y > top - 0.45 || b.input.pitch < 0.35)) {
      // Where the rungs end below or short of the edge, the arms reach the rest of the way.
      const end = this.y > top + 0.2;
      const l = ledgeInFront(b.world, b.p, inward, end ? 1.4 : 1.1, b.p.y - 0.3, b.p.y + (end ? 1.15 : 0.5));
      const over = l && overLedge(b, { p: b.p, v: b.v }, 0, l, v3(a.x, a.y, a.z));
      if (over) return new Follow(b, { verb: 'climb-up', ...over, quality: 1, error: 0, yaw: yawOf(inward) });
      const hang = end && l ? catchNow(b, l) : null;
      if (hang) return hang;
    }
    const ground = b.world.raycast(b.p, v3(0, -1, 0), BODY.stand + 0.05);
    const stepOff = climb < 0 && (ground !== null || this.y <= bottom + 0.71);
    if (stepOff || b.crouchPressed) {
      b.takeCrouch();
      return this.leave(b, ground === null);
    }
    b.face(yawOf(norm(inward)), 9);
    b.pitch.to(0.05);
    b.roll.to(climb !== 0 ? this.side * 0.05 : 0);
    b.sideways.to(climb !== 0 ? this.side * 0.02 : 0);
    b.stature.to(0.94);
    b.phase = (((this.y / 0.6) % 1) + 1) % 1;
    return null;
  }
}
