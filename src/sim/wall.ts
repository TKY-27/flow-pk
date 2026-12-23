import * as M from '../core/exact';
import { act } from './actions';
import { footLimb, other, type Body, type ModeRun } from './body';
import { catchNow } from './climb';
import { DT, type Mode } from './contract';
import { Follow } from './follow';
import { bestPushOff, type Launch, type Option, plantContact, speeds } from './launch';
import { ballistic, segEnd } from './path';
import { ledgeInFront, type Obstacle } from './perceive';
import { Stride } from './stride';
import { surfaceProps } from './surfaces';
import { BODY, G, JUMP } from './tuning';
import { add, clamp, cross, dot, len, mad, mul, norm, sub, UP, v3, yawOf, type V3 } from './vec';
import { passable } from './vault';

/** Distance of the centre of mass from the wall when a foot first reaches it, and at the deepest bend of the knee. */
const FAR = 0.78;
const NEAR = 0.36;

/**
 * Running along a wall. The speed into the wall is all there is to press with: the wall pushes back over the
 * whole run, and friction turns that push into lift. A steeper approach carries higher, a flatter one further.
 */
/** Seconds from one foot on the wall to the next. */
const CYCLE = 0.25;

export class WallRun implements ModeRun {
  readonly mode: Mode = 'wall';
  private t = 0;
  private stepT = 0;
  private press: number;
  private lost = 0;
  private readonly entry: number;
  /** Where the next foot goes. */
  private next: ReturnType<Body['world']['raycast']> = null;

  constructor(
    b: Body,
    private out: V3,
    private foot: 0 | 1,
    private distance: number,
  ) {
    b.act('wall-run');
    b.lift('leftHand');
    b.lift('rightHand');
    this.entry = b.speed;
    const into = Math.max(0.3, -dot(b.v, out));
    this.press = clamp((into * into) / (2 * Math.max(0.12, distance - NEAR)), 2, 16);
    this.stepT = CYCLE; // the first step is due at once
  }

  tick(b: Body): ModeRun | null {
    this.t += DT;
    this.stepT += DT;
    const inward = mul(this.out, -1);
    const wall = b.world.raycast({ ...b.p, y: b.p.y - 0.25 }, inward, 1.3);
    if (wall && Math.abs(wall.face.y) < 0.35) {
      this.lost = 0;
      this.distance = wall.dist;
      const n = norm(v3(wall.face.x, 0, wall.face.z), this.out);
      if (dot(n, this.out) > 0.8) this.out = norm(add(mul(this.out, 0.9), mul(n, 0.1)));
    } else this.lost += DT;

    const along = norm(cross(UP, this.out));
    const travel = dot(b.v, along) >= 0 ? along : mul(along, -1);
    const speed = dot(b.v, travel);
    const leaving = dot(b.v, this.out);
    if (b.input.jump && b.jumpPressed && this.t > 0.04 && this.distance < FAR + 0.1) {
      const kick = act.kickOff(b, this.out, this.foot);
      if (kick) return kick;
    }
    // Hands take an edge that comes within reach when the player holds on.
    if (b.input.jump && b.noGrab <= 0 && b.v.y < 1 && b.tick % 4 === 0) {
      const l = ledgeInFront(b.world, b.p, inward, 0.95, b.p.y + 0.3, b.p.y + BODY.reach);
      const hold = l && catchNow(b, l);
      if (hold) return hold;
    }
    const over = this.lost > 0.05 || (leaving > 0 && this.distance > FAR + 0.04) || b.v.y < -1.9 || speed < 1.6 || b.crouchPressed;
    if (over) {
      b.liftAll();
      b.apex = b.p.y;
      return new Stride('flight', { launched: true, foot: this.foot });
    }

    // Once the body moves away again the runner leans in and lets the push fade.
    const push = leaving < 0.2 ? this.press : Math.min(this.press, 2.2);
    const lift = Math.min(surfaceProps(wall?.surface ?? b.surface).sole * 1.15 * push, G * 0.95);
    // A wall gives no speed: the best a runner can do is to lose little.
    const keep = clamp((Math.min(b.wishSpeed, this.entry * 0.97) - speed) * 1.5, -1.5, 1);
    const a = add(add(mul(this.out, push), mul(travel, keep)), v3(0, lift - G, 0));
    b.force = v3(a.x, a.y + G, a.z);
    const delta = add(mul(b.v, DT), mul(a, 0.5 * DT * DT));
    b.v = mad(b.v, a, DT);
    const hit = b.move(delta);
    if (hit && hit.speed > 2) {
      b.emit({ type: 'bump', tick: b.tick, point: hit.point, normal: hit.normal, surface: hit.surface, speed: hit.speed });
      b.liftAll();
      return new Stride('flight', { launched: true, foot: this.foot });
    }
    b.apex = Math.max(b.apex, b.p.y);

    // Alternate planted feet, a little longer on the wall than on flat ground.
    const left = Math.max(0, CYCLE - this.stepT);
    if (left > 0.05 ? b.tick % 3 === 0 : !this.next) {
      const o = mad(mad(b.p, travel, clamp(speed * 0.06, 0.1, 0.45)), b.v, left);
      o.y -= 0.62;
      this.next = b.world.raycast(o, inward, 1.3);
    }
    if (this.next && left > 0) b.plan(footLimb(other(this.foot)), this.next.point, this.next.face, this.next.surface, left);
    if (left === 0 && wall) {
      const spot = this.next;
      this.next = null;
      this.stepT = 0;
      this.foot = other(this.foot);
      if (spot && len(sub(spot.point, b.p)) < BODY.leg + 0.08) {
        b.touch(footLimb(this.foot), spot.point, spot.face, spot.surface, 1);
        b.surface = spot.surface;
        b.step(this.foot, 'wall', (push / G) * 1.6);
      }
    }
    for (const f of [0, 1] as const) {
      const c = b.contacts[footLimb(f)];
      if (c.active && (c.time > CYCLE * 0.68 || len(sub(c.point, b.p)) > BODY.leg + 0.15)) b.lift(footLimb(f));
    }
    const lean = dot(this.out, cross(b.facing, UP));
    b.roll.to(-lean * -0.32);
    b.pitch.to(0.12);
    b.sideways.to(0);
    b.stature.to(0.92);
    b.phase = ((this.stepT / CYCLE) * 0.5 + (this.foot === 1 ? 0.5 : 0)) % 1;
    b.face(yawOf(add(mul(travel, 0.7), mul(b.look, 0.3))));
    return null;
  }
}

/** Jumps at a wall at an angle and starts running along it. */
export function wallRun(b: Body, from: Launch, dir: V3, o: Obstacle): Option | null {
  const square = -dot(o.out, dir);
  const refuse = (reason: string): null => {
    b.why?.(`wall-run: ${reason}`);
    return null;
  };
  if (square < 0.1 || square > 0.8) return refuse(`approach ${((M.asin(square) * 180) / Math.PI).toFixed(0)} degrees`);
  if (b.speed < 3.4) return refuse('too slow');
  if (o.height < 2) return refuse('wall too low');
  const away = dot(sub(b.p, o.point), o.out);
  const strideLength = b.speed * square * (from.contactTime + 0.13);
  const wait = from.nextGround && !from.standing && away - strideLength > FAR;
  const score = 2.2 - Math.max(0, square - 0.6) * 4 - (o.height < 2.5 ? 0.6 : 0);
  if (wait) return { name: 'wall-run', score, wait: (away - FAR - 0.5) / square, make: () => null };
  for (const s of speeds(b, from)) {
    // The runner angles the last step so that there is something to press with, but no more than the turn allows.
    const into = clamp(s * square, 1.5, 3.2);
    const along = norm(mad(dir, o.out, square), dir);
    const vh = add(mul(along, Math.sqrt(Math.max(0, s * s - into * into))), mul(o.out, -into));
    const toe = bestPushOff(b, from, vh, JUMP.running * 0.95 * b.can.power);
    if (!toe) {
      refuse(`no push-off at ${s.toFixed(1)} m/s`);
      continue;
    }
    const left = dot(sub(toe.state.p, o.point), o.out) - FAR;
    const time = Math.max(0.02, left / into);
    if (time > 0.6) {
      refuse('wall too far for one step');
      continue;
    }
    const fly = ballistic(toe.state, time);
    if (!passable(b, [fly], 0.15)) {
      refuse('something in the way');
      continue;
    }
    const end = segEnd(fly);
    const wall = b.world.raycast({ ...end.p, y: end.p.y - 0.25 }, mul(o.out, -1), FAR + 0.35);
    if (!wall) {
      refuse('no wall where the foot would land');
      continue;
    }
    const foot = from.foot;
    return {
      name: 'wall-run',
      score,
      make: () => {
        b.takeJump();
        const T = toe.segment.time;
        return new Follow(b, {
          verb: 'wall-run',
          segments: [toe.segment, fly],
          contacts: plantContact(b, from, T),
          poses: [
            { t: 0, pitch: b.pitch.value, roll: b.roll.value, stature: 0.88 },
            { t: T + time, pitch: 0.12, roll: 0, stature: 0.92 },
          ],
          exit: 'air',
          quality: 1,
          error: 0,
          yaw: yawOf(along),
          then: (body) => {
            body.liftAll();
            body.apex = body.p.y;
            return new WallRun(body, o.out, foot, wall.dist);
          },
        });
      },
    };
  }
  return null;
}
