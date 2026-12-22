import * as M from '../core/exact';
import type { Body, ModeRun } from './body';
import type { Rod } from './collision';
import { HandOverHand } from './bars';
import { DT, type Mode } from './contract';
import { onRod, rodDir } from './perceive';
import { Stride } from './stride';
import { surfaceProps } from './surfaces';
import { BODY, G } from './tuning';
import { add, clamp, cross, dist, dot, len, mad, mul, norm, reject, sub, UP, v3, yawOf, type V3 } from './vec';

/** Hands to centre of mass with nearly straight arms. */
const ARM = 1.06;
const HOLD = 0.2;

/** Arm tension for a body at `offset` from the hands, moving at `v`: a stiff damped tether that only pulls. */
function tension(offset: V3, v: V3, strength: number): V3 {
  const r = len(offset);
  const u = mul(offset, 1 / Math.max(r, 1e-6));
  const radial = dot(v, u);
  const around = dot(v, v) - radial * radial;
  const carry = around / Math.max(0.4, r) - G * u.y;
  // Below full length the arms fold and give way gently, so catching a bar has no jolt.
  const pull = clamp(carry + (r - ARM) * 220 + radial * 24, 0, 48 * strength);
  return mul(u, -pull);
}

/** Swinging on a bar: a pendulum the player can feed by pushing the legs along the swing. */
export class Swing implements ModeRun {
  readonly mode: Mode = 'swing';
  private t = 0;
  private slipping = 0;
  private readonly axis: V3;

  constructor(
    b: Body,
    private readonly rod: Rod,
    private hands: V3,
  ) {
    this.axis = rodDir(rod);
    b.act('swing');
    b.apex = b.p.y;
    this.grab(b, 'grab');
  }

  private grab(b: Body, kind: 'grab' | null): void {
    const right = dot(cross(b.look, UP), this.axis) >= 0 ? this.axis : mul(this.axis, -1);
    const normal = norm(reject(sub(this.hands, b.p), this.axis), UP);
    for (const [limb, s] of [['leftHand', -1], ['rightHand', 1]] as const) {
      b.lift(limb);
      b.touch(limb, onRod(this.rod, mad(this.hands, right, s * HOLD)).point, normal, this.rod.surface, 0.5);
      if (kind) b.handEvent(limb, kind, 1.5);
    }
    b.lift('leftFoot');
    b.lift('rightFoot');
  }

  tick(b: Body): ModeRun | null {
    this.t += DT;
    const strength = b.can.grip * surfaceProps(this.rod.surface).grip;
    const offset = sub(b.p, this.hands);
    const across = reject(offset, this.axis);
    const pull = tension(across, reject(b.v, this.axis), strength);
    const swingDir = norm(cross(this.axis, norm(across, v3(0, -1, 0))));
    const pace = dot(b.v, swingDir);
    // Legs pump in the direction the body is already swinging, or start it off.
    const want = b.wishSpeed > 0 ? dot(b.wish, swingDir) : 0;
    const pump = Math.abs(pace) < 0.3 || want * pace > 0 ? want * 2.4 * b.can.power : want * 1.2;
    const drift = dot(sub(b.p, this.hands), this.axis);
    const a = add(add(pull, v3(0, -G, 0)), add(mul(swingDir, pump - pace * 0.06), mul(this.axis, -drift * 40 - dot(b.v, this.axis) * 10)));
    b.force = v3(a.x, a.y + G, a.z);
    const delta = add(mul(b.v, DT), mul(a, 0.5 * DT * DT));
    b.v = mad(b.v, a, DT);
    const hit = b.move(delta);
    if (hit && hit.speed > 2) b.emit({ type: 'bump', tick: b.tick, point: hit.point, normal: hit.normal, surface: hit.surface, speed: hit.speed });
    b.apex = b.p.y;

    // Work sideways along the bar, one hand at a time.
    const side = b.wishSpeed > 0 ? dot(b.wish, this.axis) : 0;
    if (Math.abs(side) > 0.6 && Math.abs(pace) < 1.2) {
      const next = onRod(this.rod, mad(this.hands, this.axis, side * 0.55 * DT));
      this.hands = next.point;
      const trail = dist(b.contacts.leftHand.point, b.contacts.rightHand.point);
      const middle = mul(add(b.contacts.leftHand.point, b.contacts.rightHand.point), 0.5);
      if (dist(middle, this.hands) > 0.12 || trail < 0.05) this.grab(b, 'grab');
    }

    const stretched = len(across) > ARM + 0.18;
    this.slipping = stretched ? this.slipping + DT : 0;
    if (b.input.jump && b.jumpPressed && this.t > 0.08) return this.release(b, true);
    if ((b.crouchPressed && this.t > 0.1) || this.slipping > 0.08 || len(offset) > ARM + 0.26) return this.release(b, false);

    const f = b.facing;
    b.pitch.to(clamp(M.atan2(-dot(across, f), -across.y), -1.3, 1.3), 20);
    b.roll.to(0);
    b.sideways.to(0);
    b.stature.to(0.95);
    b.phase = clamp(0.5 + M.atan2(dot(across, f), -across.y) / Math.PI, 0, 1);
    const through = norm(v3(swingDir.x, 0, swingDir.z), b.look);
    b.face(yawOf(dot(through, b.look) >= 0 ? through : mul(through, -1)), 6);
    return null;
  }

  private release(b: Body, push: boolean): ModeRun {
    b.takeJump();
    b.takeCrouch();
    for (const limb of ['leftHand', 'rightHand'] as const) b.handEvent(limb, 'release', 1);
    b.liftAll();
    b.noGrab = 40;
    b.apex = b.p.y;
    const angle = M.atan2(b.v.y, Math.sqrt(b.v.x ** 2 + b.v.z ** 2));
    // Letting go while rising at about 35 degrees carries furthest.
    const quality = push ? clamp(1 - Math.abs(angle - 0.6) / 1.1, 0, 1) : 0.5;
    b.technique = { verb: 'swing', quality, error: angle - 0.6, tick: b.tick };
    b.act('jump');
    b.emit({ type: 'takeoff', tick: b.tick, verb: 'swing', point: { ...this.hands }, surface: this.rod.surface, velocity: { ...b.v }, quality });
    return new Stride('flight', { launched: true });
  }
}

/** Hanging from a cable or a sloping pipe and sliding along it. Gravity drives, friction and air hold back. */
export class Cable implements ModeRun {
  readonly mode: Mode = 'cable';
  private t = 0;
  private hands: V3;
  private speed: number;
  private readonly dir: V3;

  constructor(
    b: Body,
    private readonly rod: Rod,
    hands: V3,
  ) {
    const d = rodDir(rod);
    // Face downhill, or the way the player was moving on a level line.
    this.dir = Math.abs(d.y) > 0.03 ? (d.y < 0 ? d : mul(d, -1)) : dot(d, b.v) >= 0 ? d : mul(d, -1);
    this.hands = hands;
    this.speed = dot(b.v, this.dir);
    b.act('zipline');
    for (const limb of ['leftHand', 'rightHand'] as const) {
      b.touch(limb, hands, UP, rod.surface, 0.5, true);
      b.handEvent(limb, 'grab', 1.4);
    }
  }

  tick(b: Body): ModeRun | null {
    this.t += DT;
    const strength = b.can.grip * surfaceProps(this.rod.surface).grip;
    const offset = sub(b.p, this.hands);
    const v = b.v;
    const pull = tension(offset, sub(v, mul(this.dir, this.speed)), strength);
    // The hands run along the line with the body; a leather-gloved grip drags a little.
    const normal = Math.sqrt(Math.max(0, len(pull) ** 2 - dot(pull, this.dir) ** 2));
    const brake = b.input.crouch || dot(b.wish, this.dir) < -0.5 ? 0.35 : 0.045;
    const along = -dot(pull, this.dir) - Math.sign(this.speed) * brake * normal - 0.004 * this.speed * Math.abs(this.speed);
    const lag = dot(offset, this.dir);
    this.speed += (along + (dot(v, this.dir) - this.speed) * 20 + lag * 30) * DT * 0.6;
    const next = onRod(this.rod, mad(this.hands, this.dir, this.speed * DT));
    this.hands = next.point;

    const side = norm(cross(this.dir, UP));
    const air = mul(v, -0.012 * len(v));
    const a = add(add(pull, v3(0, -G, 0)), add(air, mul(side, -dot(v, side) * 0.5)));
    b.force = v3(a.x, a.y + G, a.z);
    const delta = add(mul(v, DT), mul(a, 0.5 * DT * DT));
    b.v = mad(v, a, DT);
    const hit = b.move(delta);
    b.apex = b.p.y;
    for (const [limb, s] of [['leftHand', -1], ['rightHand', 1]] as const) {
      b.touch(limb, mad(this.hands, this.dir, s * 0.09), UP, this.rod.surface, 0.5, true);
    }
    if (b.tick % 6 === 0 && Math.abs(this.speed) > 0.5) b.emit({ type: 'scrape', tick: b.tick, part: 'hand', point: { ...this.hands }, surface: this.rod.surface, speed: Math.abs(this.speed) });

    const end = dot(this.dir, sub(this.rod.b, this.rod.a)) > 0 ? this.rod.b : this.rod.a;
    const done = dist(end, this.hands) < 0.35 || (hit !== null && hit.speed > 1.5) || len(offset) > ARM + 0.35;
    if (done || (b.input.jump && b.jumpPressed && this.t > 0.15) || (b.crouchPressed && this.t > 0.4 && b.crouchPressAge === 0)) {
      b.takeJump();
      for (const limb of ['leftHand', 'rightHand'] as const) b.handEvent(limb, 'release', 1);
      b.liftAll();
      b.noGrab = 50;
      b.apex = b.p.y;
      b.act('jump');
      b.emit({ type: 'takeoff', tick: b.tick, verb: 'zipline', point: { ...this.hands }, surface: this.rod.surface, velocity: { ...b.v }, quality: 1 });
      return new Stride('flight', { launched: true });
    }
    b.pitch.to(clamp(-dot(offset, b.facing) * 0.6, -0.6, 0.6));
    b.roll.to(0);
    b.sideways.to(0);
    b.stature.to(0.95);
    b.phase = dist(this.hands, this.rod.a) / Math.max(1e-6, dist(this.rod.a, this.rod.b));
    b.face(yawOf(v3(this.dir.x, 0, this.dir.z)), 5);
    return null;
  }
}

/** Takes hold of a rod in the way that suits it: swing across, slide down a slope, or go along a level one by the hands. */
export const hold = (b: Body, rod: Rod, use: 'bar' | 'cable', at: V3): ModeRun =>
  use === 'bar' ? new Swing(b, rod, at) : Math.abs(rodDir(rod).y) < 0.12 ? new HandOverHand(b, rod, at) : new Cable(b, rod, at);

export type RodUse = 'bar' | 'cable' | null;

/** What a body can do with a rod: swing on level bars it faces across, travel along long or sloping ones. */
export function rodUse(rod: Rod, travel: V3): RodUse {
  const d = rodDir(rod);
  const length = dist(rod.a, rod.b);
  const facing = Math.abs(dot(norm(v3(d.x, 0, d.z)), travel));
  if (Math.abs(d.y) < 0.12 && facing < 0.75 && length > 0.5) return 'bar';
  if (Math.abs(d.y) < 0.75 && length > (Math.abs(d.y) < 0.12 ? 1.6 : 3.5)) return 'cable';
  return null;
}
