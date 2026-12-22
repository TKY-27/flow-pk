import type { Body, ModeRun } from './body';
import { DT, type Mode } from './contract';
import { footAt } from './perceive';
import { Slide } from './slide';
import { Stride } from './stride';
import { surfaceProps } from './surfaces';
import { BODY, G } from './tuning';
import { add, clamp, clampLen, len, lerp, mad, mul, smooth, v3, yawRight } from './vec';

/** Knocked down: the body folds, slides to a stop under friction and gets up. Harder falls take longer. */
export class Down implements ModeRun {
  readonly mode: Mode = 'down';
  private t = 0;
  private readonly lying: number;
  private readonly rising = 0.55;
  private fallTicks = 0;

  constructor(
    severity: number,
    private groundY: number,
  ) {
    this.lying = lerp(0.45, 1.3, severity);
  }

  tick(b: Body): ModeRun | null {
    this.t += DT;
    b.act('hard-landing');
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

    b.pitch.to(lerp(1.1, 0.2, rise), 9);
    b.roll.to(0);
    b.sideways.to(0);
    b.stature.to(lerp(0.36, 0.95, rise), 12);
    b.phase = Math.min(1, this.t / (this.lying + this.rising));
    for (const [limb, s] of [['leftHand', -1], ['rightHand', 1]] as const) {
      if (!supported || rise > 0.6) b.lift(limb);
      else if (!b.contacts[limb].active) {
        const spot = mad(mad(b.p, b.facing, 0.3), yawRight(b.yaw), s * 0.25);
        const palm = footAt(b.world, spot.x, spot.z, b.p.y + 0.2, b.p.y - 0.8);
        if (palm) {
          b.touch(limb, palm.point, palm.normal, palm.surface, 0.3, true);
          b.handEvent(limb, 'slap', 1.5);
        }
      } else if (b.contacts[limb].sliding) b.contacts[limb].point = add(b.contacts[limb].point, mul(vh, DT));
    }
    b.lift('leftFoot');
    b.lift('rightFoot');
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
    return new Stride('stand', { leg: 0.9 });
  }
}
