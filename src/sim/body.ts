import * as M from '../core/exact';
import type { CollisionWorld } from './collision';
import { DT, LIMBS, type Assist, type Contact, type InputFrame, type Limb, type Mode, type Offer, type SimEvent, type Technique, type Verb } from './contract';
import { NO_INPUT } from './contract';
import type { Rng } from '../core/rng';
import { ability, BODY, FALL, G, RUN, type Ability } from './tuning';
import { add, clamp, clamp01, clampLen, distH, dot, finite, len, lenH, lerp, mad, mul, norm, reject, sub, UP, v3, wrapAngle, yawDir, yawRight, type V3 } from './vec';

/** One physical situation of the body. `tick` returns the situation that follows, or null to stay. */
export interface ModeRun {
  readonly mode: Mode;
  tick(b: Body): ModeRun | null;
}

/** Longest a press is remembered while the button stays down, seconds. */
const OWED = 0.65;

/** Second-order follower: continuous velocity, so posture never snaps. */
export class Spring {
  velocity = 0;
  constructor(
    public value: number,
    private readonly omega: number,
  ) {}
  to(target: number, omega = this.omega): number {
    // Critically damped, integrated exactly.
    const x = this.value - target;
    const k = this.velocity + omega * x;
    const e = M.exp(-omega * DT);
    this.value = target + (x + k * DT) * e;
    this.velocity = (this.velocity - omega * k * DT) * e;
    return this.value;
  }
  set(value: number): void {
    this.value = value;
    this.velocity = 0;
  }
}

export interface Hold {
  limb: Limb;
  point: V3;
  normal: V3;
  surface: number;
}

const newContact = (): Contact => ({ active: false, point: v3(), normal: v3(0, 1, 0), weight: 0, surface: 0, sliding: false, time: 0, eta: -1 });

/** State and shared abilities of the runner. Modes decide; the body moves, touches, leans and reports. */
export class Body {
  tick = 0;
  p: V3;
  v: V3 = v3();
  /** Contact force per mass during this tick. */
  force: V3 = v3(0, 9.81, 0);
  yaw: number;
  verb: Verb = 'stand';
  verbTick = 0;
  phase = 0;
  readonly contacts: Record<Limb, Contact> = {
    leftHand: newContact(),
    rightHand: newContact(),
    leftFoot: newContact(),
    rightFoot: newContact(),
  };
  readonly pitch = new Spring(0, 11);
  readonly roll = new Spring(0, 11);
  readonly stature = new Spring(1, 16);
  readonly sideways = new Spring(0, 14);
  /** Turn of the head against the direction of movement, for a look back. */
  readonly neck = new Spring(0, 11);
  readonly arms = new Spring(0, 9);
  cadence = 0;
  /** The last landing worth feeling. */
  landed = { tick: -1e9, impact: 0 };
  /** Full turns of a roll, added on top of the pitch spring. */
  spin = 0;
  /** Hull is folded to fit low places. */
  low = false;
  /** Tick until which the legs stay tucked under the body, as over the far edge of a vault. */
  tucked = 0;
  /** Turned sideways to get out of a crack narrower than the shoulders. */
  thin = false;

  input: InputFrame = NO_INPUT;
  private before: InputFrame = NO_INPUT;
  /** Horizontal unit wish, or zero, and the speed being asked for. */
  wish: V3 = v3();
  wishSpeed = 0;
  look: V3 = v3(0, 0, -1);
  private jumpAge = Infinity;
  private crouchAge = Infinity;
  jumpHeld = 0;
  crouchHeld = 0;
  /** Seconds since crouch was let go. */
  crouchFree = Infinity;

  condition = 1;
  can: Ability = ability(1);
  exertion = 0;
  sway = 0;
  supportWidth = 1.2;
  surface = 0;
  normal: V3 = v3(0, 1, 0);
  /** Highest point since the last support, for fall damage. */
  apex: number;
  technique: Technique | null = null;
  offer: Offer | null = null;
  dead = false;
  events: SimEvent[] = [];
  /** Ticks during which hands do not grab again after letting go. */
  noGrab = 0;
  /** Where a coming take-off wants its foot, metres ahead of the body, while one is being prepared. */
  plantAt: number | null = null;
  /** Speed limit on the way to it. */
  approach = Infinity;
  /** Holds of what is about to be done, and the tick in which the hands land on them. */
  coming: { holds: Hold[]; due: number } | null = null;
  /**
   * The way the player was pushing when a climb ended on a top with a deep far side. Until they ask again, that
   * push is a wish from before they could see the drop, and it does not carry them over it. Forgotten further on.
   */
  private heeding: { way: V3; at: V3 } | null = null;
  get heeds(): boolean {
    return this.heeding !== null;
  }
  heed(): void {
    this.heeding = this.wishSpeed > 0 ? { way: { ...this.wish }, at: { ...this.p } } : null;
  }
  /** Set by tools to learn why a manoeuvre was refused. */
  why: ((reason: string) => void) | null = null;
  /** Set once the body has been advanced in this tick. */
  moved = false;
  /** Seconds during which control is reduced after a trip or a heavy landing. */
  shaken = 0;

  constructor(
    readonly world: CollisionWorld,
    readonly rng: Rng,
    public assist: Assist,
    at: V3,
    yaw: number,
  ) {
    this.p = { ...at };
    this.yaw = yaw;
    this.apex = at.y;
  }

  get speed(): number {
    return lenH(this.v);
  }
  get facing(): V3 {
    return yawDir(this.yaw);
  }
  /** Direction of travel, or of the chest when nearly still. */
  get heading(): V3 {
    return this.speed > 0.5 ? norm(v3(this.v.x, 0, this.v.z)) : this.facing;
  }
  /** Where the player wants to go: the stick when it is pushed, the view otherwise. */
  get intent(): V3 {
    return this.wishSpeed > 0 ? this.wish : this.look;
  }

  // Input ------------------------------------------------------------------------------------------------------

  listen(input: InputFrame): void {
    this.before = this.input;
    const m = Math.hypot(input.moveX, input.moveY);
    const k = m > 1 ? 1 / m : 1;
    const ok = Number.isFinite(m) && Number.isFinite(input.yaw) && Number.isFinite(input.pitch);
    this.input = ok ? { ...input, moveX: input.moveX * k, moveY: input.moveY * k, pitch: clamp(input.pitch, -1.55, 1.55) } : { ...this.before };
    this.jumpAge = this.input.jump && !this.before.jump ? 0 : this.jumpAge + DT;
    if (this.jumpAge === 0) this.pledge = 0;
    this.crouchAge = this.input.crouch && !this.before.crouch ? 0 : this.crouchAge + DT;
    this.jumpHeld = this.input.jump ? this.jumpHeld + DT : 0;
    this.crouchHeld = this.input.crouch ? this.crouchHeld + DT : 0;
    this.crouchFree = this.input.crouch ? 0 : this.crouchFree + DT;

    const { moveX, moveY, yaw } = this.input;
    const f = yawDir(yaw);
    const r = yawRight(yaw);
    const size = Math.min(1, Math.hypot(moveX, moveY));
    this.look = f;
    this.wish = size > 0.05 ? norm(add(mul(f, moveY), mul(r, moveX))) : v3();
    // Forwards is fastest; sideways and backwards a body is slower.
    const fwd = size > 0.05 ? moveY / size : 1;
    const top = this.input.sprint && fwd > 0.45 ? RUN.sprint : RUN.run;
    const cap = fwd >= 0.45 ? top : fwd >= 0 ? lerp(RUN.strafe, RUN.run, fwd / 0.45) : lerp(RUN.strafe, RUN.back, -fwd);
    // Half stick is a walk; the outer half goes up to the chosen gait.
    const analog = size < 0.5 ? (size / 0.5) * RUN.walk : lerp(RUN.walk, cap, (size - 0.5) / 0.5);
    // Running with the head turned right round costs a little.
    const back = Math.abs(this.neck.to(clamp(this.input.glance ?? 0, -2.7, 2.7))) > 1.2 ? 0.94 : 1;
    this.wishSpeed = size > 0.05 ? Math.min(analog, cap) * this.can.speed * back : 0;
    const h = this.heeding;
    if (h && (this.wishSpeed === 0 || dot(this.wish, h.way) < 0.5 || (this.input.sprint && !this.before.sprint) || this.jumpAge === 0 || distH(this.p, h.at) > 3)) this.heeding = null;
  }

  /** Fall a body takes without harm from standing height, metres: on the legs, or in a roll when one is asked for. */
  get safeFall(): number {
    const impact = this.input.crouch ? FALL.roll * 0.95 : FALL.legs * lerp(0.8, 1, this.condition);
    return (impact * impact) / (2 * G) - 0.1;
  }

  /** True while a jump press is waiting to be used: for a moment after it, and as long as the button stays down on an answer still owed. */
  get jumpPressed(): boolean {
    return this.jumpAge <= Math.max(this.assist.buffer, this.pledge, this.assist.hold && this.input.jump ? OWED : 0);
  }
  /** Seconds after the press for which it has been promised to a take-off a step or two ahead. */
  private pledge = 0;
  /** Keeps the press alive until the foot lands that a take-off is waiting for, `after` seconds from now. */
  promise(after: number): void {
    if (this.assist.hold && this.jumpPressed) this.pledge = Math.min(OWED, this.jumpAge + after);
  }
  /** True when a press or, with assistance, a held button asks for a traversal. */
  get jumpWanted(): boolean {
    return this.jumpPressed || (this.assist.hold && this.input.jump);
  }
  /** Seconds since the last jump press. */
  get jumpPressAge(): number {
    return this.jumpAge;
  }
  takeJump(): void {
    this.pledge = 0;
    this.jumpAge = Infinity;
  }
  get crouchPressed(): boolean {
    return this.crouchAge <= Math.max(0.15, this.assist.buffer);
  }
  takeCrouch(): void {
    this.crouchAge = Infinity;
  }
  /** Seconds since the last crouch press, for judging a roll. */
  get crouchPressAge(): number {
    return this.crouchAge;
  }

  // Reports ----------------------------------------------------------------------------------------------------

  emit(event: SimEvent): void {
    this.events.push(event);
  }

  act(verb: Verb): void {
    if (verb === this.verb) return;
    this.emit({ type: 'verb', tick: this.tick, verb, from: this.verb });
    this.verb = verb;
    this.verbTick = this.tick;
  }

  setCondition(c: number): void {
    this.condition = clamp01(c);
    this.can = ability(this.condition);
  }

  // Contacts ---------------------------------------------------------------------------------------------------

  touch(limb: Limb, point: V3, normal: V3, surface: number, weight: number, sliding = false): Contact {
    const c = this.contacts[limb];
    if (!c.active) c.time = 0;
    c.active = true;
    c.point = { ...point };
    c.normal = { ...normal };
    c.surface = surface;
    c.weight = weight;
    c.sliding = sliding;
    c.eta = -1;
    return c;
  }
  lift(limb: Limb): void {
    const c = this.contacts[limb];
    if (c.active) c.time = 0;
    c.active = false;
    c.weight = 0;
    c.sliding = false;
    c.eta = -1;
  }
  liftAll(): void {
    for (const l of LIMBS) this.lift(l);
  }
  /** Announces a contact that will happen, so presentation can reach for it. A limb reaches for its earliest one. */
  plan(limb: Limb, point: V3, normal: V3, surface: number, eta: number): void {
    const c = this.contacts[limb];
    if (c.active || (c.eta >= 0 && c.eta <= eta)) return;
    c.point = { ...point };
    c.normal = { ...normal };
    c.surface = surface;
    c.eta = Math.max(0, eta);
  }

  /** Emits a foot event for a contact just made. */
  step(foot: 0 | 1, kind: 'step' | 'plant' | 'land' | 'wall' | 'rung', force: number): void {
    const c = this.contacts[foot === 0 ? 'leftFoot' : 'rightFoot'];
    this.emit({ type: 'footfall', tick: this.tick, foot: foot === 0 ? 'left' : 'right', kind, point: { ...c.point }, normal: { ...c.normal }, surface: c.surface, force, speed: this.speed });
  }
  handEvent(limb: 'leftHand' | 'rightHand', kind: 'push' | 'grab' | 'slap' | 'release', force: number): void {
    const c = this.contacts[limb];
    this.emit({ type: 'hand', tick: this.tick, hand: limb === 'leftHand' ? 'left' : 'right', kind, point: { ...c.point }, normal: { ...c.normal }, surface: c.surface, force });
  }

  // Movement ---------------------------------------------------------------------------------------------------

  /** Torso hull for the current posture: lower and upper end of the capsule axis. */
  hull(p: V3 = this.p): [V3, V3] {
    if (this.low) return [{ ...p, y: p.y - 0.02 }, { ...p, y: p.y + 0.2 }];
    const s = clamp01((this.stature.value - 0.5) / 0.5);
    const top = p.y + lerp(0.3, BODY.hullHigh, s);
    let low = p.y + lerp(-0.1, BODY.hullLow, s);
    if (this.tick < this.tucked) low = Math.max(low, p.y + 0.12);
    // Hips stay above the feet that carry them, or a deep landing would ride up the edge it stands on.
    const { leftFoot, rightFoot } = this.contacts;
    for (const f of [leftFoot, rightFoot]) if (f.active && f.normal.y > 0.5) low = Math.max(low, f.point.y + BODY.radius + 0.12);
    return [{ ...p, y: Math.min(low, top - 0.15) }, { ...p, y: top }];
  }

  /**
   * Moves the hull by `delta`, sliding along what it meets. Velocity loses the part that points into a surface.
   * Returns the first contact, if any.
   */
  move(delta: V3): { normal: V3; point: V3; surface: number; speed: number } | null {
    this.moved = true;
    const start = this.p;
    let rest = delta;
    let first: { normal: V3; point: V3; surface: number; speed: number } | null = null;
    const planes: V3[] = [];
    for (let i = 0; i < 4 && len(rest) > 1e-7; i++) {
      const [a, b] = this.hull();
      const hit = this.world.sweep(a, b, this.thin ? 0.14 : BODY.radius, rest);
      if (!hit) {
        this.p = add(this.p, rest);
        break;
      }
      const length = len(rest);
      const travel = Math.max(0, hit.dist - 0.002);
      this.p = mad(this.p, rest, travel / length);
      const n = hit.normal;
      if (!first) first = { normal: n, point: hit.point, surface: hit.surface, speed: Math.max(0, -dot(this.v, n)) };
      rest = reject(mul(rest, 1 - travel / length), n);
      const into = dot(this.v, n);
      if (into < 0) this.v = mad(this.v, n, -into);
      // In a crease, only the direction along both planes is left.
      for (const q of planes) {
        if (dot(rest, q) < -1e-6) rest = v3();
        const again = dot(this.v, q);
        if (again < -1e-6) this.v = mad(this.v, q, -again);
      }
      planes.push(n);
    }
    if (first) {
      // Speed that went nowhere is gone. Without this a body held in a crack would store up a fall.
      const real = mul(sub(this.p, start), 1 / DT);
      if (dot(real, this.v) < 0.7 * dot(this.v, this.v)) this.v = clampLen(real, len(this.v));
    }
    this.separate();
    return first;
  }

  /** Works the hull out of geometry it overlaps, at most 8 mm per tick so nothing ever visibly jumps. */
  separate(): void {
    const [a, b] = this.hull();
    const radius = (this.thin ? 0.14 : BODY.radius) - 0.001;
    const all = this.world.overlaps(a, b, radius);
    const worst = all[0];
    if (!worst) return;
    let { normal } = worst;
    let { depth } = worst;
    // A post that has got inside the hull has faces pushing every way at once. Leave it by the side the body is on.
    const slim = all.filter((o) => o.depth > radius * 0.5);
    if (slim.some((o) => dot(o.normal, normal) < -0.3)) {
      const centre = mul(slim.reduce((s, o) => add(s, o.point), v3()), 1 / slim.length);
      normal = norm(v3(this.p.x - centre.x, 0, this.p.z - centre.z), mul(this.heading, -1));
      depth = radius;
    }
    this.p = mad(this.p, normal, Math.min(depth, 0.008));
    const into = dot(this.v, normal);
    if (into < 0) this.v = mad(this.v, normal, -into);
  }

  /** Whether the hull would fit at `p` with the given posture. */
  fits(p: V3, low: boolean, stature = 1): boolean {
    const s = clamp01((stature - 0.5) / 0.5);
    const a = { ...p, y: p.y + (low ? -0.02 : lerp(-0.1, BODY.hullLow, s)) };
    const b = { ...p, y: p.y + (low ? 0.2 : lerp(0.3, BODY.hullHigh, s)) };
    return !this.world.blocked(a, b, BODY.radius - 0.01);
  }

  /** Turns the chest towards `yaw` like something with inertia. */
  face(yaw: number, rate = 9): void {
    // The shoulders follow the head some of the way.
    const diff = wrapAngle(yaw + clamp(this.neck.value * 0.22, -0.55, 0.55) - this.yaw);
    this.yaw = wrapAngle(this.yaw + clamp(diff * rate, -7, 7) * DT);
  }

  /** Neutral eye position for the current posture. */
  get eye(): V3 {
    const pitch = this.pitch.value + this.spin;
    const roll = this.roll.value;
    const f = this.facing;
    const r = yawRight(this.yaw);
    const reach = lerp(0.36, BODY.eye, clamp01((this.stature.value - 0.35) / 0.65));
    const up = reach * M.cos(pitch) * M.cos(roll);
    const e = mad(mad(this.p, f, reach * M.sin(pitch) + 0.07 * M.cos(this.spin)), r, reach * M.sin(roll) * M.cos(pitch) + this.sideways.value);
    e.y += up;
    return e;
  }

  /** Shoulder joint for the current posture. A folded back is a round one, and brings the shoulders closer to the hips. */
  shoulder(side: -1 | 1): V3 {
    const pitch = this.pitch.value + this.spin;
    const roll = this.roll.value;
    const back = lerp(0.29, 0.45, clamp01((this.stature.value - 0.36) / 0.4));
    const s = mad(mad(this.p, this.facing, back * M.sin(pitch)), yawRight(this.yaw), back * M.sin(roll) * M.cos(pitch) + side * BODY.shoulder * M.cos(roll));
    s.y += back * M.cos(pitch) * M.cos(roll) - side * BODY.shoulder * M.sin(roll);
    return s;
  }

  get healthy(): boolean {
    return finite(this.p) && finite(this.v);
  }
}

export const footLimb = (foot: 0 | 1): 'leftFoot' | 'rightFoot' => (foot === 0 ? 'leftFoot' : 'rightFoot');
export const other = (foot: 0 | 1): 0 | 1 => (foot === 0 ? 1 : 0);
/** −1 for the left foot, +1 for the right. */
export const sideOf = (foot: 0 | 1): -1 | 1 => (foot === 0 ? -1 : 1);
export const WORLD_UP = UP;
