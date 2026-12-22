import * as M from '../core/exact';
import type { Body, ModeRun } from './body';
import { DT, type Mode } from './contract';
import { footAt } from './perceive';
import { Slide } from './slide';
import { Stride } from './stride';
import { surfaceProps } from './surfaces';
import { BODY, G } from './tuning';
import { add, clamp, clampLen, dist, dot, len, lerp, mad, mul, smooth, sub, v3, yawRight } from './vec';

/** Seconds from the feet to the palms, and how far from the shoulder they go down: with the elbows a little bent. */
const SLAP = 0.14;
const PALM = 0.58;

/**
 * Knocked down: the body folds, slides to a stop under friction and gets up. Harder falls take longer. With way on it
 * goes forward onto the hands and pushes up from them. Without, or backwards, it sits down hard, props itself on the
 * hands behind and gets up over one knee and one hand.
 */
export class Down implements ModeRun {
  readonly mode: Mode = 'down';
  private t = 0;
  private readonly lying: number;
  private readonly rising: number;
  private fallTicks = 0;
  private readonly slapped = { leftHand: false, rightHand: false };

  constructor(
    severity: number,
    private groundY: number,
    private readonly back = false,
    /** The side the body gets up over. */
    private readonly side: -1 | 1 = 1,
  ) {
    this.lying = lerp(0.35, 1, severity) * (back ? 0.8 : 1);
    this.rising = back ? 0.7 : 0.45;
  }

  tick(b: Body): ModeRun | null {
    this.t += DT;
    b.act(this.back ? 'back-fall' : 'hard-landing');
    b.low = this.t < this.lying + this.rising * 0.6 || b.dead || !b.fits(b.p, false, 0.9);
    const ground = footAt(b.world, b.p.x, b.p.z, b.p.y + 0.1, b.p.y - 1.5);
    if (ground) this.groundY = ground.point.y;
    const rise = b.dead ? 0 : smooth((this.t - this.lying) / this.rising);
    const height = lerp(0.3, BODY.stand * 0.95, rise);
    const supported = ground !== null && b.p.y - this.groundY < height + 0.08;
    const omega = 18;
    const ay = supported ? clamp((this.groundY + height - b.p.y) * omega * omega - 2 * omega * b.v.y, -G, 160) : -G;
    const vh = v3(b.v.x, 0, b.v.z);
    const stop = Math.min(len(vh) / DT, supported ? surfaceProps(b.surface).cloth * (ay + G) + (rise > 0 ? 3 : 0) : 0);
    const ah = clampLen(mul(vh, -1e6), stop);
    b.force = v3(ah.x, ay + G, ah.z);
    const delta = mul(b.v, DT);
    b.v = add(b.v, v3(ah.x * DT, ay * DT, ah.z * DT));
    b.move(delta);
    if (supported && len(vh) > 0.6 && b.tick % 8 === 0) b.emit({ type: 'scrape', tick: b.tick, part: 'body', point: v3(b.p.x, this.groundY, b.p.z), surface: b.surface, speed: len(vh) });

    // Up from the seat goes forward over the knee first, then straight.
    const over = M.sin(Math.PI * rise);
    b.pitch.to(this.back ? lerp(-0.75, 0.15, rise) + 0.75 * over : lerp(1.26, 0.2, rise), 11);
    b.roll.to(this.back ? this.side * 0.4 * over : 0);
    b.sideways.to(0);
    b.stature.to(lerp(0.36, 0.95, rise), 12);
    b.phase = Math.min(1, this.t / (this.lying + this.rising));
    for (const [limb, s] of [['leftHand', -1], ['rightHand', 1]] as const) {
      // Getting up over one side, that hand stays down longest.
      const c = b.contacts[limb];
      const short = c.active && dist(c.point, b.shoulder(s)) > PALM + 0.08;
      if (!supported || short || rise > (this.back ? (s === this.side ? 0.7 : 0.12) : 0.6)) b.lift(limb);
      else if (!c.active && rise === 0) {
        // Forward the palms go down as far ahead as the arms reach, where the eyes are, a moment after the feet.
        const ahead = this.back ? -0.24 : clamp(Math.sqrt(Math.max(0, PALM ** 2 - (b.shoulder(s).y - this.groundY) ** 2)) + dot(sub(b.shoulder(s), b.p), b.facing), 0.3, 0.85);
        const wait = this.back ? 0 : SLAP - this.t;
        const spot = mad(mad(mad(b.p, b.facing, ahead), yawRight(b.yaw), s * 0.24), vh, Math.max(0, wait));
        const palm = footAt(b.world, spot.x, spot.z, b.p.y + 0.2, b.p.y - 0.8);
        if (palm && wait > 0) b.plan(limb, palm.point, palm.normal, palm.surface, wait);
        else if (palm && (!this.slapped[limb] || len(vh) < 0.9)) {
          // The palm stays where it struck and the body goes past it. It only comes down again once the body lies still.
          b.touch(limb, palm.point, palm.normal, palm.surface, 0.3);
          if (!this.slapped[limb]) b.handEvent(limb, 'slap', 1.5);
          this.slapped[limb] = true;
        }
      }
    }
    for (const [limb, s] of [['leftFoot', -1], ['rightFoot', 1]] as const) {
      // Sitting, the legs are out in front with the heels down.
      if (!this.back || !supported) b.lift(limb);
      else if (!b.contacts[limb].active) {
        const spot = mad(mad(b.p, b.facing, 0.62), yawRight(b.yaw), s * 0.13);
        const heel = footAt(b.world, spot.x, spot.z, b.p.y + 0.2, b.p.y - 0.8);
        if (heel) b.touch(limb, heel.point, heel.normal, heel.surface, 0.1, true);
      } else if (b.contacts[limb].sliding) b.contacts[limb].point = add(b.contacts[limb].point, mul(vh, DT));
    }
    b.apex = b.p.y;
    this.fallTicks = supported ? 0 : this.fallTicks + 1;
    if (this.fallTicks > 24) {
      // Went over an edge while down.
      b.low = false;
      return new Stride('flight', { launched: true });
    }
    if (b.dead || rise < 1) return null;
    if (!b.fits(b.p, false, 0.9)) {
      // No room to stand: crawl.
      b.liftAll();
      return new Slide(0);
    }
    b.low = false;
    b.liftAll();
    // Whoever has just got up looks where they are before they run off an edge.
    b.heed();
    return new Stride('stand', { leg: 0.9 });
  }
}
