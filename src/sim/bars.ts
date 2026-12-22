import * as M from '../core/exact';
import type { Body, ModeRun } from './body';
import type { Rod } from './collision';
import { DT, type Mode } from './contract';
import { Follow } from './follow';
import { bestPushOff, type Launch, type Option, plantContact, pushOff } from './launch';
import { ballistic, push, riseSpeed, segEnd, type State, withinStrength } from './path';
import { onRod, rodDir } from './perceive';
import { Regrip } from './regrip';
import { Stride } from './stride';
import { surfaceProps } from './surfaces';
import { BODY, G, JUMP } from './tuning';
import { add, clamp, clampLen, dist, dot, mad, mul, sub, UP, v3, yawOf, yawRight, type V3 } from './vec';
import { passable } from './vault';

/**
 * Bars that are not swung on: shot through feet first underneath, or travelled along by the hands.
 */

/** Height range of a bar over the feet for an underbar. Lower ones are vaulted, higher ones are swung on. */
const LOW = 1.15;
const HIGH = 2.15;

/** Legs first through the gap between a bar and whatever is below it. */
export function underbar(b: Body, from: Launch, dir: V3): Option | null {
  if (b.speed < 2.2 || from.standing) return null;
  const feet = b.p.y - BODY.stand;
  for (const rod of b.world.rodsNear(b.p, 4)) {
    const d = rodDir(rod);
    if (Math.abs(d.y) > 0.12 || Math.abs(dot(d, dir)) > 0.6 || rod.radius > 0.06 || rod.radius < 0.012) continue;
    // Where the line of travel passes under it, seen from above.
    const denom = dir.x * d.z - dir.z * d.x;
    const s = ((rod.a.x - b.p.x) * dir.z - (rod.a.z - b.p.z) * dir.x) / denom;
    if (s < 0.3 || s > dist(rod.a, rod.b) - 0.3) continue;
    const bar = mad(rod.a, d, s);
    const height = bar.y - feet;
    const away = dot(sub(bar, b.p), dir);
    if (height < LOW || height > HIGH || away < 0.4 || away > 1.6 + b.speed * 0.5) continue;
    // The gap: down to the next thing below, at the bar itself.
    const below = b.world.raycast({ ...bar, y: bar.y - rod.radius - 0.05 }, v3(0, -1, 0), 3);
    const sill = below ? below.point.y : bar.y - 3;
    const gap = bar.y - rod.radius - sill;
    // With room to walk through there is nothing to do.
    if (gap < 0.62 || gap > 1.5) continue;
    const stride = b.speed * (from.contactTime + 0.13);
    if (from.nextGround && away - stride > 0.9) return { name: 'underbar', score: 2.7, wait: away - 1.1, make: () => null };
    // The hips pass midway through the lower part of the gap, on their back.
    const hips = Math.max(sill + 0.3, bar.y - 0.72);
    for (const k of [0.95, 0.85, 0.72]) {
      const v = b.speed * k;
      const probe = bestPushOff(b, from, mul(dir, v), 1.6);
      if (!probe) continue;
      const time = (away - 0.5 - dot(sub(probe.state.p, b.p), dir)) / v;
      if (time < 0.02) continue;
      const toe = pushOff(b, from, mul(dir, v), clamp(riseSpeed(hips + 0.06 - probe.state.p.y, time), 0.2, JUMP.running * b.can.power));
      if (!toe) continue;
      const fly = ballistic(toe.state, time);
      const at = segEnd(fly);
      const hold = 1.05 / v;
      // The arms carry most of the weight for that moment, so the hips keep nearly the height they came with.
      const sink = at.v.y * 0.45 - 0.25;
      const through: State = { p: { ...mad(at.p, dir, 1.05), y: at.p.y + ((at.v.y + sink) / 2) * hold }, v: { ...mul(dir, v), y: sink } };
      if (through.p.y < sill + 0.2 || at.v.y > 1) continue;
      const swing = push('arms', at, through, hold);
      if (!withinStrength(swing, b.can.grip * surfaceProps(rod.surface).grip) || !passable(b, [fly, swing], 0.12)) {
        b.why?.('underbar: no room or not enough grip');
        continue;
      }
      const side = yawRight(yawOf(dir));
      const t0 = toe.segment.time;
      const t1 = t0 + time;
      const t2 = t1 + hold;
      const hand = (limb: 'leftHand' | 'rightHand', w: number) => ({ limb, from: t1, to: t2, point: onRod(rod, mad(bar, side, w)).point, normal: UP, surface: rod.surface, weight: 0.5 });
      return {
        name: 'underbar',
        score: 2.8,
        make: () => {
          b.takeJump();
          return new Follow(b, {
            verb: 'underbar',
            segments: [toe.segment, fly, swing],
            contacts: [...plantContact(b, from, t0), hand('leftHand', -0.2), hand('rightHand', 0.2)],
            poses: [
              { t: 0, pitch: b.pitch.value, roll: b.roll.value, stature: 0.85 },
              { t: t1, pitch: -0.75, roll: 0, stature: 0.62 },
              { t: t2, pitch: -0.85, roll: 0, stature: 0.62 },
            ],
            exit: 'air',
            quality: 1,
            error: 0,
            yaw: yawOf(dir),
            then: (body) => {
              body.liftAll();
              body.apex = body.p.y;
              return new Stride('flight', { launched: true });
            },
          });
        },
      };
    }
  }
  return null;
}

/** How far a hand reaches on, and seconds per reach. */
const REACH = 0.36;
const BEAT = 0.42;
/** Seconds of it in which the reaching hand holds nothing. */
const FREE = 0.21;
const UNDER = 1.02;

/** Along a level pipe or cable by the hands. One hand always holds; the body sways under them. */
export class HandOverHand implements ModeRun {
  readonly mode: Mode = 'cable';
  private t = 0;
  private lead: 'leftHand' | 'rightHand' = 'rightHand';
  private readonly moves = new Regrip();
  /** Distance along the rod of each hand. */
  private at: Record<'leftHand' | 'rightHand', number>;

  constructor(
    b: Body,
    private readonly rod: Rod,
    hands: V3,
  ) {
    const s = dist(rod.a, onRod(rod, hands).point);
    const forward = dot(b.look, rodDir(rod)) >= 0 ? 1 : -1;
    const length = dist(rod.a, rod.b);
    this.at = { leftHand: clamp(s - 0.12 * forward, 0.05, length - 0.05), rightHand: clamp(s + 0.12 * forward, 0.05, length - 0.05) };
    b.act('hand-over-hand');
    b.lift('leftFoot');
    b.lift('rightFoot');
    for (const limb of ['leftHand', 'rightHand'] as const) this.grip(b, limb);
  }

  private grip(b: Body, limb: 'leftHand' | 'rightHand'): void {
    b.lift(limb);
    b.touch(limb, mad(this.rod.a, rodDir(this.rod), this.at[limb]), UP, this.rod.surface, 0.5);
    b.handEvent(limb, 'grab', 0.9);
  }

  tick(b: Body): ModeRun | null {
    this.t += DT;
    const d = rodDir(this.rod);
    const length = dist(this.rod.a, this.rod.b);
    const want = b.wishSpeed > 0 ? dot(b.wish, d) : 0;
    const going = Math.abs(want) > 0.4 ? Math.sign(want) : 0;
    const beat = BEAT / Math.max(0.5, b.can.power);
    for (const limb of this.moves.tick(b) as ('leftHand' | 'rightHand')[]) {
      this.at[limb] = dist(this.rod.a, b.contacts[limb].point);
      b.handEvent(limb, 'grab', 0.9);
      this.lead = limb;
      this.t = 0;
    }
    if (going !== 0 && !this.moves.busy() && this.t > beat - FREE) {
      // The hand behind reaches past the one in front.
      const rear = (this.at.leftHand - this.at.rightHand) * going < 0 ? 'leftHand' : 'rightHand';
      const front = rear === 'leftHand' ? 'rightHand' : 'leftHand';
      const next = clamp(this.at[front] + going * REACH, 0.05, length - 0.05);
      if (Math.abs(next - this.at[front]) > 0.08) {
        this.moves.send(b, { limb: rear, point: mad(this.rod.a, d, next), normal: UP, surface: this.rod.surface }, 0.5, FREE);
      }
    }
    // Hang under the middle of the hands, a little behind the one that has just reached.
    const middle = (this.at.leftHand + this.at.rightHand) / 2;
    const target = mad(this.rod.a, d, middle);
    target.y -= UNDER;
    const pace = going !== 0 ? mul(d, (going * REACH * 0.5) / beat) : v3();
    const a = clampLen(add(mul(sub(target, b.p), 42), mul(sub(pace, b.v), 9)), 16);
    b.force = v3(a.x, a.y + G, a.z);
    b.v = mad(b.v, a, DT);
    b.move(mul(b.v, DT));
    b.apex = b.p.y;

    const far = Math.max(dist(b.contacts.leftHand.point, b.p), dist(b.contacts.rightHand.point, b.p)) > BODY.reach + 0.12;
    const jump = b.input.jump && b.jumpPressed && this.t > 0.05;
    const ground = b.world.raycast(b.p, v3(0, -1, 0), BODY.stand + 0.02);
    if (jump || b.crouchPressed || far || ground || b.can.grip * surfaceProps(this.rod.surface).grip < 0.3) {
      if (jump) {
        // A swing of the legs gives a small throw the way the player looks.
        b.v = add(b.v, add(mul(b.intent, 1.5 * b.can.power), v3(0, 0.9 * b.can.power, 0)));
        b.takeJump();
      }
      b.takeCrouch();
      for (const limb of ['leftHand', 'rightHand'] as const) b.handEvent(limb, 'release', 0.8);
      b.liftAll();
      b.noGrab = 45;
      b.act(jump ? 'jump' : 'drop');
      return new Stride('flight', { launched: true });
    }
    const sway = this.lead === 'rightHand' ? 1 : -1;
    b.pitch.to(clamp(-dot(sub(b.p, target), b.facing) * 0.8, -0.4, 0.4));
    b.roll.to(going !== 0 ? sway * 0.13 * M.sin((Math.PI * Math.min(this.t, beat)) / beat) : 0);
    b.sideways.to(0);
    b.stature.to(0.95);
    b.phase = clamp(this.t / beat, 0, 0.999);
    if (going !== 0) b.face(yawOf(mul(v3(d.x, 0, d.z), going)), 5);
    else b.face(yawOf(b.look), 5);
    return null;
  }
}
