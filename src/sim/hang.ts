import { act } from './actions';
import type { Body, ModeRun } from './body';
import { HANG_OUT, hangPoint, overLedge, upwards } from './climb';
import { DT, type Mode } from './contract';
import { Follow } from './follow';
import { type PathContact, push } from './path';
import { edgeAt, footAt, type Ledge, ledges } from './perceive';
import { change, climbDown, leadsOn, reachOn, fallTo, swingIn } from './onto';
import { Regrip } from './regrip';
import { Stride } from './stride';
import { surfaceProps } from './surfaces';
import { BODY, G } from './tuning';
import { palms, passable } from './vault';
import { add, clamp, clampLen, cross, dist, dot, mad, mul, norm, sub, UP, v3, yawOf, type V3 } from './vec';

/** How far a hand reaches on along an edge, and how long it is in the air. */
const REGRAB = 0.38;
const REACH = 0.19;

/** Hanging from an edge by the hands, feet against the wall if there is one. */
export class Hang implements ModeRun {
  readonly mode: Mode = 'hang';
  private t = 0;
  private swing = 0;
  /** Which hand moves next while shimmying. */
  private lead: -1 | 1 = 1;
  private travelled = 0;
  /** Seconds the player has been pulling away from the wall. */
  private back = 0;
  /** Going along by itself to a place where the edge can be climbed over. */
  private way: -1 | 0 | 1 = 0;
  /** What the stick asked for sideways when that began. */
  private steer = 0;
  /** Sides on which something stopped it. */
  private barred: (-1 | 1)[] = [];
  private readonly moves = new Regrip();

  constructor(
    b: Body,
    private ledge: Ledge,
    /** Edges on this wall that led nowhere, so that nobody climbs up and down between them. */
    private readonly tried: readonly V3[] = [],
  ) {
    b.act('hang');
    b.apex = b.p.y;
  }

  /** Unit vector along the edge, to the climber's right when facing the wall. */
  private get along(): V3 {
    return norm(cross(mul(this.ledge.out, -1), UP));
  }

  tick(b: Body): ModeRun | null {
    this.t += DT;
    const l = this.ledge;
    const inward = mul(l.out, -1);
    for (const limb of this.moves.tick(b)) if (limb === 'leftHand' || limb === 'rightHand') b.handEvent(limb, 'grab', 0.6);
    if (!this.moves.busy() && (!b.contacts.leftHand.active || !b.contacts.rightHand.active)) this.grab(b);

    // The body is a damped pendulum under the hands.
    const target = hangPoint(l);
    const pull = sub(target, b.p);
    const a = clampLen(add(mul(pull, 90), mul(b.v, -15)), 30);
    b.force = v3(a.x, a.y + G, a.z);
    b.v = mad(b.v, a, DT);
    b.move(mul(b.v, DT));
    b.apex = b.p.y;

    // A fresh press at once; a held button or stick after the body has settled, so that hanging still reads as a hang.
    const wantsUp = b.jumpPressed || (this.t > 0.22 && b.tick % 8 === 0 && (upwards(b, inward) || (b.assist.hold && b.input.jump)));
    const away = dot(b.look, l.out) > 0.35 || (b.wishSpeed > 0 && dot(b.wish, l.out) > 0.6);
    if (wantsUp && this.t > 0.05) {
      if (away) {
        const off = act.kickOff(b, l.out, 0, true);
        if (off) return off;
      }
      // With nothing to land on out there, up is what is left.
      const over = overLedge(b, { p: b.p, v: b.v }, 0, l, v3(b.force.x, b.force.y - G, b.force.z));
      if (over) {
        b.takeJump();
        return new Follow(b, { verb: 'climb-up', ...over, poses: over.poses, quality: 1, error: 0, yaw: yawOf(inward) });
      }
      const next = this.onward(b, inward);
      if (next) return next;
    }
    // Pulling back means down, where down is harmless.
    this.back = b.wishSpeed > 0 && dot(b.wish, l.out) > 0.7 && !b.input.jump ? this.back + DT : 0;
    const down = this.back > 0.3 && b.world.raycast(b.p, v3(0, -1, 0), BODY.stand + b.safeFall) !== null;
    if ((b.crouchPressed && this.t > 0.1) || down) {
      b.takeCrouch();
      const ground = down || b.world.raycast(b.p, v3(0, -1, 0), BODY.stand + b.safeFall) !== null;
      return (ground ? null : swingIn(b, l) ?? fallTo(b, l)) ?? this.letGo(b);
    }
    // Hands give out only when badly hurt or on something nobody can hold.
    if (b.can.grip * surfaceProps(l.surface).grip < 0.3 && this.t > 1.2) return this.letGo(b);
    // Something keeps the body too far from the edge to hold it.
    if (Math.max(dist(b.contacts.leftHand.point, b.p), dist(b.contacts.rightHand.point, b.p), dist(l.point, b.p) + 0.08) > BODY.reach + 0.12) return this.letGo(b);

    const wish = b.wishSpeed > 0 ? dot(b.wish, this.along) : 0;
    if (this.way === 0 || wantsUp) this.steer = wish;
    // The stick as it was at the press does not speak against the way that was found. Moving it does.
    else if (Math.abs(wish - this.steer) > 0.5 || b.crouchPressed) this.way = 0;
    const side = this.way || wish;
    if (Math.abs(side) > 0.45 && (!away || this.way !== 0)) {
      const before = this.travelled;
      const next = this.shimmy(b, Math.sign(side) as -1 | 1);
      if (next) return next;
      if (this.way !== 0 && this.travelled === before) {
        // Something is in the way there. The press still counts.
        b.why?.(`hang: blocked to the ${this.way > 0 ? 'right' : 'left'}`);
        this.barred.push(this.way);
        this.way = 0;
        const other = this.onward(b, inward, true);
        if (other) return other;
      }
    } else {
      this.travelled = 0;
      b.act('hang');
    }
    b.face(yawOf(inward), 10);
    b.pitch.to(0.04);
    b.roll.to(this.swing);
    b.sideways.to(0);
    b.stature.to(0.96);
    this.swing *= 0.97;
    b.phase = (this.travelled / REGRAB) % 1;
    return null;
  }

  /**
   * This edge cannot be climbed over from here. A press still leads somewhere: up to the next edge, along to a place where
   * there is room, off to something across, down to the ground or to the edge below, or at least along.
   */
  private onward(b: Body, inward: V3, pressed = b.jumpPressed): ModeRun | null {
    const tried = [...this.tried, this.ledge.point];
    const up = reachOn(b, this.ledge, tried);
    if (up) return up;
    const beside = (s: number, d: number): Ledge | null => this.near(b, mad(this.ledge.point, this.along, s * d), inward);
    for (let d = 0.35; d < 3.2; d += 0.35) {
      for (const s of [1, -1] as const) {
        const l = this.barred.includes(s) ? null : beside(s, d);
        if (l && leadsOn(b, l)) {
          b.why?.(`hang: room to climb over ${d.toFixed(2)} m to the ${s > 0 ? 'right' : 'left'}`);
          this.way = s;
          return null;
        }
      }
    }
    // Leaning on into the wall asks for up. Everything else takes a press.
    if (!pressed) return null;
    const floor = b.world.raycast(b.p, v3(0, -1, 0), BODY.stand + b.safeFall);
    const leave = act.kickOff(b, this.ledge.out, 0, true) ?? (floor ? this.letGo(b) : climbDown(b, this.ledge, tried));
    if (leave) return leave;
    // To the side the player looks at, if the edge runs on there.
    const eye = dot(b.look, this.along) < 0 ? -1 : 1;
    const run = (s: -1 | 1): number => (this.barred.includes(s) ? 0 : [0.4, 0.7, 1, 1.3, 1.6].filter((d) => beside(s, d)).length);
    const back = -eye as -1 | 1;
    b.why?.(`hang: no way up or down; edge to the right ${run(1)}, to the left ${run(-1)} of 5`);
    if (run(eye) + run(back) > 0) this.way = run(eye) >= Math.min(2, run(back)) ? eye : back;
    return null;
  }

  private letGo(b: Body): ModeRun {
    b.liftAll();
    b.noGrab = 45;
    b.act('drop');
    return new Stride('flight', { launched: true });
  }

  /** Puts the hands on the edge and the feet on the wall. */
  private grab(b: Body): void {
    for (const s of [-1, 1] as const) this.place(b, s, 0.22);
    this.feet(b);
  }

  private place(b: Body, s: -1 | 1, width: number, time = 0): boolean {
    const spot = mad(mad(this.ledge.point, this.along, s * width), this.ledge.out, -0.05);
    const hold = footAt(b.world, spot.x, spot.z, spot.y + 0.25, spot.y - 0.3);
    const limb = s < 0 ? 'leftHand' : 'rightHand';
    if ((!hold || dist(hold.point, b.p) > BODY.reach + 0.1) && b.contacts[limb].active) return false;
    if (hold && time > 0) {
      this.moves.send(b, { limb, point: hold.point, normal: hold.normal, surface: this.ledge.surface }, 0.48, time);
      return true;
    }
    b.lift(limb);
    const near = hold ?? b.world.closest(this.ledge.point, 0.1);
    b.touch(limb, near ? near.point : this.ledge.point, hold ? hold.normal : UP, this.ledge.surface, 0.48);
    b.handEvent(limb, 'grab', 0.6);
    return true;
  }

  private feet(b: Body): void {
    const l = this.ledge;
    for (const s of [-1, 1]) {
      const o = { ...mad(mad(l.point, this.along, s * 0.12), l.out, HANG_OUT), y: l.point.y - BODY.hang - 0.52 - s * 0.06 };
      const hit = b.world.raycast(o, mul(l.out, -1), 0.8);
      const limb = s < 0 ? 'leftFoot' : 'rightFoot';
      b.lift(limb);
      if (hit) b.touch(limb, hit.point, hit.face, hit.surface, 0.02);
    }
  }

  /** Hand over hand along the edge, round corners when the edge turns. */
  private shimmy(b: Body, dir: -1 | 1): ModeRun | null {
    const l = this.ledge;
    const speed = 0.8 * b.can.grip;
    const step = mul(this.along, dir * speed * DT);
    const inward = mul(l.out, -1);
    const ahead = mad(l.point, this.along, dir * (0.26 + speed * DT));
    const wall = b.world.raycast({ ...mad(l.point, l.out, 0.2), y: l.point.y - 0.4 }, mul(this.along, dir), 0.42);
    if (wall && Math.abs(wall.face.y) < 0.3) return this.corner(b, norm(v3(wall.face.x, 0, wall.face.z)), wall.point);
    const next = this.near(b, ahead, inward);
    if (!next) {
      // The edge ends or turns away: look round the outside corner.
      const past = mad(mad(l.point, this.along, dir * 0.62), inward, 0.3);
      const face = b.world.raycast({ ...past, y: l.point.y - 0.08 }, mul(this.along, -dir), 0.7);
      const round = face && Math.abs(face.face.y) < 0.3 ? this.corner(b, norm(v3(face.face.x, 0, face.face.z)), face.point) : null;
      if (round) return round;
      // Over a gap an arm can span.
      for (const d of [0.55, 0.75, 0.95, 1.15]) {
        const beyond = this.near(b, mad(l.point, this.along, dir * d), inward);
        const run = beyond && change(b, l, beyond, this.tried);
        if (run) return run;
      }
      return null;
    }
    // Follow the edge as it bends or slopes, a little at a time.
    const here = this.near(b, add(l.point, step), inward) ?? next;
    const out = norm(add(mul(l.out, 0.94), mul(here.out, 0.06)), l.out);
    const point = add(l.point, step);
    point.y += clamp(here.point.y - point.y, -0.006, 0.006);
    const face = dot(sub(here.point, point), l.out);
    this.ledge = { ...here, point: mad(point, l.out, clamp(face, -0.004, 0.004)), out };
    this.travelled += speed * DT;
    b.act('shimmy');
    this.swing = clamp(this.swing + dir * 0.004, -0.12, 0.12);
    // One hand always holds; the other reaches on once it trails too far.
    const hand = this.lead === dir ? dir : (-dir as -1 | 1);
    const c = b.contacts[hand < 0 ? 'leftHand' : 'rightHand'];
    const offset = dot(sub(c.point, this.ledge.point), this.along) * dir;
    if (!this.moves.busy() && offset < (hand === dir ? 0.22 : -0.22) - REGRAB / 2 + speed * REACH) {
      // It lands where the body will need it by then.
      const lead = REGRAB / 2 + speed * REACH;
      this.place(b, hand, 0.22 + (hand === dir ? lead : -lead), REACH);
      this.lead = this.lead === 1 ? -1 : 1;
      if (this.lead === 1) this.feet(b);
    }
    return null;
  }

  private near(b: Body, p: V3, inward: V3): Ledge | null {
    const all = ledges(b.world, p, inward, p.y - 0.22, p.y + 0.22);
    if (all[0]) return all[0];
    const flat = edgeAt(b.world, mad(p, inward, 0.03), inward, this.ledge.surface);
    return flat && footAt(b.world, p.x + inward.x * 0.05, p.z + inward.z * 0.05, p.y + 0.15, p.y - 0.1) ? flat : null;
  }

  private corner(b: Body, out: V3, face: V3): ModeRun | null {
    if (dot(out, this.ledge.out) > 0.85) return null;
    const inward = mul(out, -1);
    const spot = { ...mad(face, inward, 0), y: this.ledge.point.y };
    const along = norm(cross(inward, UP));
    // Take hold a hand's breadth past the corner.
    const shift = dot(sub(this.ledge.point, spot), along) > 0 ? -1 : 1;
    for (const d of [0.3, 0.2, 0.42]) {
      for (const s of [shift, -shift]) {
        const l = ledges(b.world, mad(spot, along, s * d), inward, spot.y - 0.25, spot.y + 0.25)[0];
        if (!l || dist(l.point, b.p) > BODY.reach + 0.35) continue;
        const goal = hangPoint(l);
        if (!b.fits(goal, false, 0.95)) continue;
        // An outside corner is in the way: swing out round it. Inside a corner the way is free.
        const outside = dot(sub(goal, this.ledge.point), this.ledge.out) < 0.2;
        const time = clamp(dist(goal, b.p) / 1.1, 0.5, 1);
        const from = { p: b.p, v: b.v };
        const to = { p: goal, v: v3() };
        const via = { p: { ...mad(mad(spot, this.ledge.out, HANG_OUT + 0.04), out, HANG_OUT + 0.04), y: (b.p.y + goal.y) / 2 }, v: mul(sub(goal, b.p), 1.2 / time) };
        const segments = outside
          ? [push('arms', from, via, time / 2, v3(), v3()), push('arms', via, to, time / 2, v3(), v3())]
          : [push('arms', from, to, time, v3(), v3())];
        if (!passable(b, segments, 0.12)) continue;
        const grip = palms(b, l.point, inward, 0.05);
        if (!grip) continue;
        // The hand on the side of the corner goes round it first, the other follows.
        const first = dot(sub(goal, b.p), this.along) > 0 ? 'rightHand' : 'leftHand';
        const hand = (limb: 'leftHand' | 'rightHand'): PathContact[] => {
          const [off, on] = limb === first ? [0.12, 0.4] : [0.5, 0.8];
          const old = b.contacts[limb];
          return [
            { limb, from: 0, to: time * off, point: old.point, normal: UP, surface: l.surface, weight: 0.5 },
            { limb, from: time * on, to: time + 1, point: limb === 'leftHand' ? grip.left : grip.right, normal: grip.normal, surface: grip.surface, weight: 0.5 },
          ];
        };
        return new Follow(b, {
          verb: 'corner',
          segments,
          contacts: [...hand('leftHand'), ...hand('rightHand')],
          poses: [
            { t: 0, pitch: 0.05, roll: 0, stature: 0.95 },
            { t: time, pitch: 0.05, roll: 0, stature: 0.95 },
          ],
          exit: 'hang',
          quality: 1,
          error: 0,
          yaw: yawOf(inward),
          then: (body) => new Hang(body, l),
        });
      }
    }
    return null;
  }
}
