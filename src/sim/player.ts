import { Rng } from '../core/rng';
import { Body, type ModeRun } from './body';
import type { CollisionWorld } from './collision';
import { ASSIST, DT, HEAD, LIMBS, type Assist, type Contact, type HeadProfile, type InputFrame, type Limb, type Mode, type PlayerSnapshot, type SimEvent, type Verb } from './contract';
import { Down } from './down';
import { Head } from './head';
import { Stride } from './stride';
import { BODY, G } from './tuning';
import { clamp01, dist, lerp, mad, v3, yawRight, type V3 } from './vec';

export interface PlayerOptions {
  /** Ground position of the feet. */
  at: V3;
  yaw?: number;
  seed?: number;
  assist?: Assist;
  head?: HeadProfile;
}

/** The runner. Call `step` once per tick with an input frame, then read `snapshot()` and `drain()`. */
export class Player {
  private readonly b: Body;
  private run: ModeRun;
  private near = 0;
  private readonly head: Head;

  constructor(world: CollisionWorld, options: PlayerOptions) {
    const { at, yaw = 0, seed = 1, assist = ASSIST.light, head = HEAD.comfortable } = options;
    this.b = new Body(world, new Rng(seed), assist, { x: at.x, y: at.y + BODY.stand, z: at.z }, yaw);
    this.run = new Stride('stand');
    this.head = new Head(head, this.b.eye.y);
  }

  /** Movement-relevant health, 0..1. Scales speed, jump power, grip and steadiness together. */
  set condition(value: number) {
    this.b.setCondition(value);
  }
  get condition(): number {
    return this.b.condition;
  }
  set assist(value: Assist) {
    this.b.assist = value;
  }
  get assist(): Assist {
    return this.b.assist;
  }
  set headProfile(value: HeadProfile) {
    this.head.profile = value;
  }
  get position(): V3 {
    return this.b.p;
  }
  get velocity(): V3 {
    return this.b.v;
  }
  get mode(): Mode {
    return this.run.mode;
  }
  get verb(): Verb {
    return this.b.verb;
  }
  get yaw(): number {
    return this.b.yaw;
  }
  get eye(): V3 {
    return this.b.eye;
  }
  get exertion(): number {
    return this.b.exertion;
  }
  /** 1 standing .. 0.35 folded. */
  get stature(): number {
    return this.b.stature.value;
  }
  get dead(): boolean {
    return this.b.dead;
  }

  /** Longest shoulder-to-palm distance of the hands in contact. An arm reaches about 0.66 m, 0.75 with the shoulder. */
  get armStretch(): number {
    const { leftHand, rightHand } = this.b.contacts;
    return Math.max(leftHand.active ? dist(leftHand.point, this.b.shoulder(-1)) : 0, rightHand.active ? dist(rightHand.point, this.b.shoulder(1)) : 0);
  }

  /** Receives the reason whenever a manoeuvre is considered and refused. For tools. */
  set onRefusal(f: ((reason: string) => void) | null) {
    this.b.why = f;
  }

  /** Adds momentum from outside: a tackle, a blast, a moving deck. Metres per second. */
  shove(dv: V3): void {
    this.b.v = { x: this.b.v.x + dv.x, y: this.b.v.y + dv.y, z: this.b.v.z + dv.z };
    if (Math.hypot(dv.x, dv.y, dv.z) > 1.5) this.b.shaken = Math.max(this.b.shaken, 0.5);
    this.b.liftAll();
    this.b.spin = 0;
    this.b.low = false;
    this.run = new Stride('flight');
  }

  /** Adds momentum without breaking the current movement: a bump, a pull, a held sleeve. Metres per second. */
  push(dv: V3): void {
    this.b.v = { x: this.b.v.x + dv.x, y: this.b.v.y + dv.y, z: this.b.v.z + dv.z };
  }

  /** Knocked off the feet. `severity` 0..1 decides how long it takes to get up. */
  knock(dv: V3, severity: number): void {
    this.push(dv);
    this.b.liftAll();
    this.b.spin = 0;
    const f = this.b.facing;
    this.run = new Down(severity, this.b.p.y - BODY.stand, dv.x * f.x + dv.z * f.z < 0, dv.x * f.z - dv.z * f.x > 0 ? 1 : -1);
  }

  /** An independent copy in the same world, for trying out inputs. It produces exactly what the original would. */
  clone(): Player {
    const seen = new Map<object, object>([[this.b.world, this.b.world]]);
    const copy = <T>(value: T): T => {
      if (typeof value !== 'object' || value === null) return value;
      const known = seen.get(value);
      if (known) return known as T;
      const out = (Array.isArray(value) ? [] : Object.create(Object.getPrototypeOf(value))) as Record<string, unknown>;
      seen.set(value, out);
      for (const key of Object.keys(value)) out[key] = copy((value as Record<string, unknown>)[key]);
      return out as T;
    };
    const twin = copy(this) as Player;
    twin.b.events = [];
    twin.b.why = null;
    return twin;
  }

  /** Stands somewhere else, as if nothing had happened on the way. */
  place(at: V3, yaw: number): void {
    const { b } = this;
    const fresh = new Player(b.world, { at, yaw, assist: b.assist, head: this.head.profile });
    fresh.condition = b.condition;
    fresh.b.tick = fresh.b.verbTick = b.tick;
    fresh.b.why = b.why;
    this.become(fresh);
  }

  /** Goes on as another body in the same world: position, speed, stride, breath and gaze. For a scene that hands over to play. */
  become(other: Player): void {
    Object.assign(this, other.clone());
  }

  step(input: InputFrame): void {
    const b = this.b;
    b.tick++;
    for (const limb of LIMBS) {
      const c = b.contacts[limb];
      c.time += DT;
      c.eta = -1;
    }
    b.listen(input);
    // Whoever takes over within a tick also moves the body in it, so a change of mode never costs a frozen frame.
    b.moved = false;
    for (let i = 0; i < 4 && !b.moved; i++) {
      const next = this.run.tick(b);
      if (next) this.run = next;
    }
    if (!b.moved) {
      // No mode found anything to do with this body. Gravity always does.
      b.liftAll();
      this.run = new Stride('flight');
      this.run.tick(b);
    }
    this.effort();
    this.head.step(b, this.run.mode);
    if (b.tick % 6 === 0) this.passing();
  }

  /** Events since the last call, oldest first. */
  drain(): SimEvent[] {
    const events = this.b.events;
    this.b.events = [];
    return events;
  }

  private effort(): void {
    const b = this.b;
    const work = clamp01((b.speed / 7.6) ** 2 * 0.75 + (this.run.mode === 'ground' || this.run.mode === 'air' ? 0 : 0.35) + Math.max(0, b.force.y / G - 3) * 0.1);
    b.exertion += (work - b.exertion) * DT * (work > b.exertion ? 0.16 : 0.055);
  }

  /** Reports geometry that goes by close to the head at speed. */
  private passing(): void {
    const b = this.b;
    const speed = Math.hypot(b.v.x, b.v.y, b.v.z);
    if (this.near > 0) this.near--;
    if (speed < 3.5 || this.near > 0) return;
    const eye = b.eye;
    const right = yawRight(b.yaw);
    const sides = [[-1, v3(-right.x, 0, -right.z), 0.55], [1, right, 0.55], [0, v3(0, 1, 0), 0.45]] as const;
    for (const [side, dir, max] of sides) {
      const hit = b.world.raycast(eye, dir, max);
      if (!hit) continue;
      b.emit({ type: 'near-miss', tick: b.tick, point: hit.point, distance: hit.dist, speed, side, surface: hit.surface });
      this.near = 5;
      return;
    }
  }

  snapshot(): PlayerSnapshot {
    const b = this.b;
    const down = b.world.raycast(b.p, v3(0, -1, 0), 61);
    const contacts = {} as Record<Limb, Contact>;
    for (const limb of LIMBS) {
      const c = b.contacts[limb];
      contacts[limb] = { ...c, point: { ...c.point }, normal: { ...c.normal } };
    }
    return {
      tick: b.tick,
      mode: this.run.mode,
      verb: b.verb,
      phase: b.phase,
      cadence: this.run.mode === 'ground' ? b.cadence : 0,
      verbTime: (b.tick - b.verbTick) * DT,
      com: { ...b.p },
      position: { ...b.p, y: b.p.y - BODY.stand * lerp(1, b.stature.value, 0.8) },
      velocity: { ...b.v },
      force: { ...b.force },
      yaw: b.yaw,
      viewYaw: b.input.yaw + b.neck.value,
      viewPitch: b.input.pitch,
      torsoPitch: b.pitch.value + b.spin,
      torsoRoll: b.roll.value,
      stature: b.stature.value,
      contacts,
      eye: { ...(this.head.eye ?? b.eye) },
      head: this.head.pose(b),
      surface: b.surface,
      normal: { ...b.normal },
      altitude: down ? Math.max(0, down.dist - BODY.stand) : 60,
      supportWidth: b.supportWidth,
      armSpread: clamp01(b.arms.value),
      sway: b.sway,
      condition: b.condition,
      exertion: b.exertion,
      technique: b.technique,
      offer: b.offer,
      dead: b.dead,
    };
  }
}

/** Blends two consecutive snapshots for display between ticks. Discrete fields come from the newer one. */
export function interpolate(a: PlayerSnapshot, b: PlayerSnapshot, t: number): PlayerSnapshot {
  const mix = (p: V3, q: V3): V3 => mad(p, { x: q.x - p.x, y: q.y - p.y, z: q.z - p.z }, t);
  const angle = (p: number, q: number): number => p + (q - p - 2 * Math.PI * Math.round((q - p) / (2 * Math.PI))) * t;
  return {
    ...b,
    com: mix(a.com, b.com),
    position: mix(a.position, b.position),
    velocity: mix(a.velocity, b.velocity),
    force: mix(a.force, b.force),
    yaw: angle(a.yaw, b.yaw),
    viewYaw: angle(a.viewYaw, b.viewYaw),
    viewPitch: lerp(a.viewPitch, b.viewPitch, t),
    torsoPitch: angle(a.torsoPitch, b.torsoPitch),
    torsoRoll: lerp(a.torsoRoll, b.torsoRoll, t),
    stature: lerp(a.stature, b.stature, t),
    armSpread: lerp(a.armSpread, b.armSpread, t),
    sway: lerp(a.sway, b.sway, t),
    eye: mix(a.eye, b.eye),
    head: { position: mix(a.head.position, b.head.position), yaw: lerp(a.head.yaw, b.head.yaw, t), pitch: angle(a.head.pitch, b.head.pitch), roll: lerp(a.head.roll, b.head.roll, t) },
  };
}
