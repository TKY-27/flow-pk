import * as M from '../core/exact';
import { act } from './actions';
import type { Body, ModeRun } from './body';
import { DT, type Mode } from './contract';
import { footAt } from './perceive';
import { Stride } from './stride';
import { surfaceProps } from './surfaces';
import { BODY, G } from './tuning';
import { add, clamp, clamp01, dist, dot, len, lerp, mad, mul, reject, v3, yawOf, yawRight, type V3 } from './vec';

const HEIGHT = 0.4;
/** Below this speed a slide is over. */
const END = 1.5;

/** Sliding on one hip: friction of cloth and shoe takes the speed, gravity along the slope gives it back. */
export class Slide implements ModeRun {
  readonly mode: Mode = 'slide';
  private t = 0;
  private air = 0;
  /** Seconds spent under something with no room to stand, and the way out of it. */
  private stuck = 0;
  private out: V3 | null = null;

  constructor(private readonly foot: 0 | 1) {}

  /** Share of the friction that acts. Thrown into it at speed, the body skims on heel and hip before it sits down heavily. */
  private grip(speed: number): number {
    return lerp(speed > 4 ? 0.12 : 0.6, 1, clamp01((this.t - 0.45) / 0.25));
  }

  tick(b: Body): ModeRun | null {
    this.t += DT;
    b.act('slide');
    b.low = true;
    const right = yawRight(yawOf(b.heading));
    const ground = footAt(b.world, b.p.x, b.p.z, b.p.y + 0.05, b.p.y - 1.25);
    const height = ground ? b.p.y - ground.point.y : Infinity;
    const n = ground ? ground.normal : v3(0, 1, 0);
    const near = height < HEIGHT + 0.12 || (this.t < 0.45 && height < BODY.stand + 0.1);
    this.air = near ? 0 : this.air + DT;

    let ay = -G;
    let ah: V3 = v3();
    if (ground && near) {
      b.surface = ground.surface;
      b.normal = n;
      // The body drops onto the hip in about a third of a second, then follows the ground.
      const slopeV = -(n.x * b.v.x + n.z * b.v.z) / n.y;
      const target = ground.point.y + HEIGHT / Math.max(0.6, n.y);
      const omega = 15;
      // Crawling, nobody presses up against what is overhead, and hands and knees drag less than a hip.
      const crawls = this.stuck > 0;
      ay = clamp((target - b.p.y) * omega * omega - 2 * omega * (b.v.y - slopeV), -G * 0.75, crawls ? 3 : 90);
      const load = ay + G;
      const vt = reject(b.v, n);
      const speed = len(vt);
      const mu = surfaceProps(ground.surface).cloth * (crawls ? 0.3 : this.grip(speed));
      const friction = speed > 0.05 ? mul(vt, -Math.min(mu * Math.min(load, 2 * G), speed / DT) / speed) : v3();
      // Weight on one side steers a little.
      const steer = clamp(dot(b.wish, right), -1, 1) * Math.min(1.6, speed * 0.4);
      ah = v3(friction.x + (n.x / n.y) * load + right.x * steer, 0, friction.z + (n.z / n.y) * load + right.z * steer);
    }
    b.force = v3(ah.x, ay + G, ah.z);
    const delta = add(mul(b.v, DT), v3(0.5 * ah.x * DT * DT, 0.5 * ay * DT * DT, 0.5 * ah.z * DT * DT));
    b.v = add(b.v, v3(ah.x * DT, ay * DT, ah.z * DT));
    const hit = b.move(delta);
    if (hit && hit.normal.y < 0.5 && hit.speed > 1.5) {
      b.emit({ type: 'bump', tick: b.tick, point: hit.point, normal: hit.normal, surface: hit.surface, speed: hit.speed });
    }
    b.apex = Math.max(b.p.y, this.air > 0 ? b.apex : -Infinity);

    this.limbs(b, ground !== null && near, right);
    b.pitch.to(-0.95, 9);
    b.roll.to(this.foot === 0 ? -0.15 : 0.15);
    b.sideways.to(0);
    b.stature.to(0.42, 12);
    b.phase = Math.min(1, this.t / 1.2);
    b.face(yawOf(b.heading), 6);
    const speed = b.speed;
    if (near && b.tick % 6 === 0 && speed > 0.5) b.emit({ type: 'scrape', tick: b.tick, part: 'body', point: v3(b.p.x, b.p.y - HEIGHT, b.p.z), surface: b.surface, speed });

    if (this.air > 0.14) {
      b.liftAll();
      b.low = false;
      b.apex = b.p.y;
      return new Stride('flight', { launched: true, leg: 0.8 });
    }
    // Standing up needs room. Without it the slide becomes a crawl until there is some.
    const clear = b.fits(ground ? { ...b.p, y: ground.point.y + BODY.stand * 0.88 } : b.p, false, 0.9);
    const wantsUp = this.t > 0.35 && (!b.input.crouch || b.jumpWanted || speed < END);
    if (wantsUp && clear && near && ground) {
      if (b.jumpPressed && speed > 2) {
        const hop = act.slideJump(b, this.foot);
        if (hop) return hop;
      }
      return this.rise(b);
    }
    // Too low to stand but high enough to walk bent.
    if (wantsUp && !clear && near && ground && b.fits({ ...b.p, y: ground.point.y + BODY.stand * 0.6 }, false, 0.55)) return this.rise(b, 0.56, 0.56);
    if (speed < END && !clear) {
      // Scramble out: hands and feet push towards the wish, or back the way the space opens.
      if (this.stuck > 0.5 && b.tick % 60 === 0) this.out = wayOut(b);
      const want = this.out ?? (b.wishSpeed > 0 ? b.wish : b.heading);
      const push = mad(mul(want, 1.4), v3(b.v.x, 0, b.v.z), -1);
      b.v = mad(b.v, push, Math.min(1, 6 * DT));
      this.stuck += DT;
    } else {
      this.stuck = 0;
      this.out = null;
    }
    return null;
  }

  private rise(b: Body, leg = 0.62, duck = 1): ModeRun {
    b.low = false;
    b.liftAll();
    b.apex = b.p.y;
    return new Stride('stand', { leg, duck, foot: this.foot });
  }

  private limbs(b: Body, down: boolean, right: V3): void {
    if (!down) {
      b.liftAll();
      return;
    }
    const f = b.heading;
    const side = this.foot === 0 ? -1 : 1;
    const place = (limb: 'leftFoot' | 'rightFoot' | 'leftHand' | 'rightHand', forward: number, across: number, weight: number): void => {
      const s = mad(mad(b.p, f, forward), right, across);
      const hold = footAt(b.world, s.x, s.z, b.p.y + 0.1, b.p.y - 0.8);
      const arm = limb === 'leftHand' ? dist(hold?.point ?? s, b.shoulder(-1)) : limb === 'rightHand' ? dist(hold?.point ?? s, b.shoulder(1)) : 0;
      // They come down as the hip does, not in the tick in which the slide begins.
      const wait = (limb.endsWith('Hand') ? 0.24 : 0.12) - this.t;
      if (wait > 0) {
        b.lift(limb);
        if (hold) b.plan(limb, mad(hold.point, v3(b.v.x, 0, b.v.z), wait), hold.normal, hold.surface, wait);
      } else if (hold && arm < BODY.arm) b.touch(limb, hold.point, hold.normal, hold.surface, weight, true);
      else b.lift(limb);
    };
    place(side < 0 ? 'leftFoot' : 'rightFoot', 0.72, side * 0.08, 0.3);
    place(side < 0 ? 'rightFoot' : 'leftFoot', 0.3, -side * 0.16, 0.2);
    place(side < 0 ? 'rightHand' : 'leftHand', -0.42, -side * 0.3, 0.15);
    b.lift(side < 0 ? 'leftHand' : 'rightHand');
  }
}

/** Where somebody lying under something crawls to: the nearest place with room to stand, or else as far as it goes. */
function wayOut(b: Body): V3 {
  const [low, high] = b.hull();
  let best = { score: -1, dir: b.heading };
  for (let i = 0; i < 12; i++) {
    const dir = { x: M.sin((i * Math.PI) / 6), y: 0, z: M.cos((i * Math.PI) / 6) };
    const far = b.world.sweep(low, high, BODY.radius - 0.02, mul(dir, 3))?.dist ?? 3;
    let score = far;
    for (let d = 0.3; d <= far; d += 0.3) {
      const at = mad(b.p, dir, d);
      const ground = footAt(b.world, at.x, at.z, at.y + 0.1, at.y - 1);
      if (!ground || !b.fits({ ...at, y: ground.point.y + BODY.stand * 0.88 }, false, 0.9)) continue;
      score = 10 - d;
      break;
    }
    if (score > best.score) best = { score, dir };
  }
  return best.dir;
}
