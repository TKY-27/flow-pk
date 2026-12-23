import * as M from '../../core/exact';
import { Rng } from '../../core/rng';
import { type Flight, passes, shoot, silhouette, type Target } from '../combat/ballistics';
import { bodies } from '../combat/bodies';
import { Health, Hold, RunnerGun } from '../combat/runner';
import { type Layout, type Mover, Things } from '../combat/things';
import type { CollisionWorld } from '../collision';
import { DT, NO_INPUT, type InputFrame, type SimEvent } from '../contract';
import type { NavMap } from '../nav/graph';
import type { Player } from '../player';
import { surfaceProps } from '../surfaces';
import { BODY, FALL } from '../tuning';
import { clamp, clamp01, dist, distH, dot, len, lenH, mad, mul, norm, sub, v3, yawDir, yawOf, yawRight, type V3 } from '../vec';
import type { Act, ActionFrame, BodyPart, Difficulty, GameEvent, Helicopter, HoldSnapshot, HumanKind, HuntEvent, HuntSnapshot, Outcome, UnitKind, Voice } from './contract';
import { NO_ACTION } from './contract';
import { Director } from './director';
import { Kestrel } from './kestrel';
import { control, think } from './mind';
import { type District, Net } from './net';
import { RULES, type Rules } from './rules';
import { ScoreKeeper } from './score';
import { EYES, hearing, type Noise, noiseOf, noticing, sighting, type Subject, SUN, visible } from './senses';
import { Speech } from './speech';
import { Unit } from './unit';

export interface HuntOptions {
  world: CollisionWorld;
  player: Player;
  map: NavMap;
  seed: number;
  difficulty: Difficulty;
  /** Landing sites in story order: first the hospital, last the pilot station. `at` is on the ground. */
  sites: readonly { id: string; at: V3 }[];
  layout?: Layout;
  district?: District;
  /** Height of the street at a place. Defaults to the lowest ground of the map. */
  streetY?: (p: V3) => number;
}

/** Height of a body that has gone under. The lowest quay is at 2.6 m. */
const SEA = 0.3;
const secs = (s: number): number => Math.round(s * 120);
/** `street` and `deck` are open: seen from far away. A lane, a yard and everything with a roof line of its own are not. */
export type Ground = 'roof' | 'lane' | 'street' | 'deck' | 'mole';
const PART: Readonly<Record<BodyPart, number>> = { head: 1.7, chest: 1, belly: 1, leftArm: 0.6, rightArm: 0.6, leftLeg: 0.75, rightLeg: 0.75 };

/**
 * The whole hunt: the runner, the people after the runner, what they know, shoot, drop and break. Call `step` once per
 * tick instead of `player.step`, then read `snapshot()` and `drain()`.
 */
export class Hunt {
  tick = 0;
  readonly world: CollisionWorld;
  readonly player: Player;
  readonly map: NavMap;
  readonly rules: Rules;
  readonly rng: Rng;
  readonly speech: Speech;
  readonly net: Net;
  readonly director: Director;
  readonly things: Things;
  readonly runnerHealth: Health;
  readonly gun: RunnerGun;
  readonly score = new ScoreKeeper();
  readonly units: Unit[] = [];
  readonly kestrels: Kestrel[] = [];
  readonly holds: Hold[] = [];
  readonly sites: HuntOptions['sites'];
  /** Cells in front of doors that lead down into buildings. */
  readonly doors: number[] = [];
  private readonly doorPoints: V3[];
  readonly streetY: (p: V3) => number;
  readonly district: District;
  /** What the runner is on, and for how many seconds they have been in the open there. */
  ground: Ground = 'roof';
  exposed = 0;
  private calledAt = -1e9;
  /** Speed of the line that the runner has kept to since `since`. */
  private readonly line = { v: v3(), y: 0, since: 0 };

  act: Act = 1;
  goal: { site: string; position: V3 };
  legLength: number;
  onMole = false;
  helicopter: Helicopter;
  outcome: Outcome | null = null;

  events: HuntEvent[] = [];
  private log: GameEvent[] = [];
  view = { yaw: 0, pitch: 0 };
  suppression = 0;
  strikeAt = -1e9;
  handsReady = 0;
  wallKickAt = -1e9;
  landedAt = -1e9;
  bumpedAt = -1e9;
  foamReady = 0;
  kestrelReady = 0;
  private struck = false;
  private readonly subject: Subject;
  /** When the last hands let go, and where the runner was looking before they came. */
  freed: { tick: number; yaw: number } | null = null;
  private readonly swings: { unit: Unit; due: number }[] = [];
  /** Arms on their way to the runner. */
  private readonly reaches: { unit: Unit; due: number }[] = [];
  private nextId = 1;
  private seenBefore = false;
  /** Seconds since anybody last saw the runner. */
  unseenFor = 0;
  private lastShotAt = -1e9;
  private lastHurtAt = -1e9;
  private stillFor = 0;
  private slow: { scale: number; from: number; seconds: number } | null = null;
  private slowT = 0;
  private moments = { count: 0, last: -1e9 };
  private pull = 0;
  private jerk = 0;
  /** Decisions waiting for their turn: at most one way is planned per tick. */
  private planTurn = 0;
  private readonly voices: Record<HumanKind, Voice[]>;

  constructor(o: HuntOptions) {
    this.world = o.world;
    this.player = o.player;
    this.map = o.map;
    this.rules = RULES[o.difficulty];
    this.rng = new Rng(o.seed * 7919 + 17);
    this.sites = o.sites;
    this.goal = { site: o.sites[0]!.id, position: { ...o.sites[0]!.at } };
    this.legLength = distH(o.player.position, this.goal.position);
    this.helicopter = { site: this.goal.site, state: 'inbound', remaining: 0 };
    this.runnerHealth = new Health(this.rules);
    this.gun = new RunnerGun(this.rng.fork());
    this.things = new Things(o.world, o.map, this.rng.fork(), o.layout ?? {});
    const now = (): HuntEvent[] => this.events;
    this.speech = new Speech(now);
    this.district = o.district ?? (() => null);
    this.net = new Net(o.map, this.rules, this.speech, now, this.district, (a, b) => o.world.clear(a, b));
    this.director = new Director(this);
    const lowest = o.map.grid.bounds.min.y;
    this.streetY = o.streetY ?? (() => lowest + 0.5);
    const seen = new Set<number>();
    for (const l of o.map.links) {
      if (l.kind !== 'stair' || l.rise < 0 || seen.has(l.to)) continue;
      seen.add(l.to);
      this.doors.push(l.to);
    }
    this.doorPoints = this.doors.map((c) => o.map.grid.at(c));
    this.subject = { com: { ...o.player.position }, velocity: v3(), stature: 1, lit: true };
    this.voices = { warden: ['w2', 'w1', 'w3'], interceptor: ['i1', 'i2'], marksman: ['mk'] };
  }

  get seconds(): number {
    return this.tick * DT;
  }

  // One tick ---------------------------------------------------------------------------------------------------------

  step(input: InputFrame, action: ActionFrame = NO_ACTION): void {
    this.tick++;
    const { player } = this;
    const over = this.outcome !== null;
    const attack = !over && action.attack && !this.struck;
    this.struck = action.attack;
    if (attack) this.strikeAt = this.tick;
    this.view = { yaw: input.yaw, pitch: input.pitch };

    player.step(over ? { ...NO_INPUT, yaw: input.yaw, pitch: input.pitch } : this.held(input));
    const noises: Noise[] = [];
    const signs: V3[] = [];
    const own = player.drain();
    for (const e of own) this.felt(e, noises);
    this.watch();

    this.look();
    this.net.step(this.tick, this.units);
    this.speech.step(this.tick);
    this.move();
    const landed = bodies(this, attack);
    this.close();
    this.struggle(input);
    this.swing_();
    this.arms(attack && !landed, input);
    this.setBack();
    this.fly();
    this.things.step(this.movers(), this.tick, this.events, noises, signs);
    this.listen(noises, signs);
    if (!over) this.director.step();
    this.feel(input);
    this.log.push(...own, ...this.events);
    this.events = [];
  }

  /** Everything since the last call, the runner's movement events included, oldest first. */
  drain(): GameEvent[] {
    const { log } = this;
    this.log = [];
    return log;
  }

  /** Being held changes what legs can do. The hands of others are real: they are dragged along. */
  private held(input: InputFrame): InputFrame {
    // A button hammered to get loose is not a wish to jump off the roof once loose.
    if (this.holds.length === 0) {
      this.heldJump &&= input.jump;
      return this.heldJump ? { ...input, jump: false } : input;
    }
    const grip = Math.max(...this.holds.map((h) => h.grip));
    const hands = this.holds.filter((h) => h.kind === 'grab').length;
    if (hands === 0) return input;
    const v = this.player.velocity;
    this.player.push(mul(v3(v.x, 0, v.z), -Math.min(0.5, (2.2 + hands * 2.2) * grip * DT)));
    // Nobody wants the clerk dead: whoever holds on leans back from a rim, and a leap off it does not happen.
    this.brace(v);
    if (input.jump && !this.heldJump) this.jerk += 0.12;
    this.heldJump = input.jump;
    return { ...input, jump: false, sprint: input.sprint && grip < 0.45, moveX: input.moveX * (1 - grip * 0.35), moveY: input.moveY * (1 - grip * 0.35) };
  }
  private heldJump = false;

  /** Takes out the part of a movement that leads over a drop. */
  private brace(v: V3): void {
    const { player: p } = this;
    if (p.mode !== 'ground' && p.mode !== 'down') return;
    const speed = lenH(v);
    if (speed > 0.05 && this.rim(p.position, mul(v3(v.x, 0, v.z), 1 / speed))) p.push(v3(-v.x, 0, -v.z));
  }
  /** A drop deeper than two metres within a step in this direction. */
  rim(at: V3, dir: V3, far = 0.95): boolean {
    const step = mad(at, dir, far);
    return !this.world.raycast({ ...step, y: at.y - BODY.stand + 0.75 }, v3(0, -1, 0), 2.75);
  }

  private felt(e: SimEvent, noises: Noise[]): void {
    const n = noiseOf(e);
    if (n) noises.push(n);
    this.score.move(e);
    if (e.type === 'verb') {
      if (e.verb === 'wall-kick') this.wallKickAt = this.tick;
      if (e.verb === 'catch' && this.player.velocity.y < -5) this.moment('catch');
      if (e.verb === 'roll' || e.verb === 'wall-kick') this.jerk += 0.3;
    } else if (e.type === 'takeoff') {
      this.jerk += 0.08;
      const near = distH(e.point, this.goal.position);
      if (this.act === 3 && this.helicopter.state === 'waiting' && near < 16 && near > 3 && this.drop(e.point, e.velocity) > 5) this.moment('final-jump');
    } else if (e.type === 'landing') {
      this.landedAt = this.tick;
      if (e.result === 'hard') this.hurt(clamp((e.impact - 5.5) * 0.07, 0.05, 0.6), 'fall', null, e.point);
      if (e.result === 'fatal' && !this.foothold) {
        this.hurt(1, 'fall', null, e.point);
        this.finish('fell');
      }
    }
  }
  private drop(p: V3, v: V3): number {
    const ahead = mad(p, norm(v3(v.x, 0, v.z)), 1.6);
    const hit = this.world.raycast({ ...ahead, y: p.y + 1 }, v3(0, -1, 0), 40);
    return hit ? hit.dist - 1 : 40;
  }

  /** Refreshes what there is to be seen. */
  private watch(): void {
    const s = this.subject;
    const p = this.player;
    s.com = { ...p.position };
    s.velocity = { ...p.velocity };
    s.stature = p.mode === 'slide' ? 0.4 : p.stature;
    if (this.tick % 24 === 1) {
      s.lit = this.world.clear(p.position, mad(p.position, SUN, 60));
      this.survey();
    }
    const { line } = this;
    if (len(sub(v3(s.velocity.x, 0, s.velocity.z), line.v)) > 1.4 || Math.abs(s.com.y - line.y) > 0.6) Object.assign(line, { v: v3(s.velocity.x, 0, s.velocity.z), y: s.com.y, since: this.tick });
    s.steady = (this.tick - line.since) * DT;
    if (p.position.y < this.map.grid.bounds.min.y - 20) this.finish('fell');
  }

  /** Ground at street level. */
  low(p: V3): boolean {
    return p.y < this.streetY(p) + 2.5;
  }
  /** The kind of ground at a place on it, apart from how open a street is. */
  groundAt(p: V3): Ground {
    const name = this.district(p);
    if (name === 'mole' && p.y < 9) return 'mole';
    if (name === 'viaduct' && p.y > 14) return 'deck';
    return this.low(p) ? 'street' : 'roof';
  }

  /** Where marksmen have the runner: on the railway at once, on an open street after half a minute of it. */
  get overlooked(): boolean {
    return this.ground === 'deck' || (this.ground === 'street' && this.exposed >= 25);
  }

  private survey(): void {
    const p = this.player.position;
    let ground = this.groundAt({ ...p, y: p.y - BODY.stand });
    if (ground === 'street') {
      // Two metres up: over parked cars, not over vans and trees, so one side may be blocked.
      const far = (a: number): number => this.world.raycast({ ...p, y: p.y + 1.05 }, yawDir(a), 60)?.dist ?? 60;
      const spans = [0, 1, 2, 3].map((i) => far((i * Math.PI) / 4) + far((i * Math.PI) / 4 + Math.PI));
      if (Math.min(...spans) < 9 || Math.max(...spans) < 45 || !this.world.clear(p, { ...p, y: p.y + 20 })) ground = 'lane';
    }
    this.ground = ground;
    const open = ground === 'street' || ground === 'deck';
    this.exposed = clamp(this.exposed + (open ? 0.2 : -0.2), 0, 30);
    // The street has eyes: whoever stands at a window or sits in a coach says who is running there on such a day.
    if (ground !== 'street' || this.rules.alone || this.outcome || this.exposed < this.rules.callout || this.tick < this.calledAt + secs(3)) return;
    this.calledAt = this.tick;
    this.net.report(this.tick, sighting(this.tick, { ...p, y: p.y + 8 }, this.subject, this.rng.range(-1, 1)), null);
  }

  // Eyes and ears ----------------------------------------------------------------------------------------------------

  private look(): void {
    const { subject: s, things, world, tick } = this;
    const dt = 12 * DT;
    for (const u of this.units) {
      if ((tick + u.id * 5) % 12 !== 0) continue;
      if (!u.able) {
        u.sees = false;
        continue;
      }
      if (tick % 24 < 12) u.look(tick);
      else u.look(tick);
      const eye = u.eye;
      const eyes = u.kind === 'marksman' && u.settled ? EYES.scope : EYES.person;
      const d = dist(eye, s.com);
      u.share = d < eyes.range * 3.2 ? visible(world, things.veil, eye, s) : 0;
      const knows = this.net.alarm !== 'quiet' || u.own !== null;
      // Whoever has been told to let go looks at the way to where they are going.
      const off = this.net.hold && u.order?.kind === 'hide' && d > 7;
      const rate = off ? 0 : noticing(eyes, eye, u.gaze, s, u.share) * (knows ? 2.6 : 1);
      if (rate > 0) {
        u.alert = clamp01(u.alert + (rate * dt) / 1.05);
      } else u.alert = Math.max(0, u.alert - dt * (off ? 1.2 : knows ? 0.25 : 0.12));
      const sees = u.share > 0 && rate > 0 && u.alert >= (u.sees ? 0.35 : 0.7);
      if (sees) {
        if (!u.sees) this.noticed(u, eye);
        u.own = sighting(tick, eye, s, u.rng.range(-1, 1));
        u.seenTick = tick;
        u.watch += dt;
        // Keep talking while the runner is in view, but not without a break.
        if (tick - u.spokeAt > secs(2.4)) {
          u.spokeAt = tick;
          this.net.report(tick, u.own, u);
          if (u.gesture === 'none') u.act('radio', 0.8);
        }
      } else if (u.sees) u.watch = 0;
      u.sees = sees;
      u.glint = u.kind === 'marksman' && u.settled ? this.glint(u) : 0;
    }
    for (const k of this.kestrels) {
      if (!k.flying || (tick + k.id * 5) % 12 !== 0) continue;
      const share = visible(world, things.veil, k.position, s);
      const rate = noticing(EYES.drone, k.position, k.gaze, s, share) * 2;
      k.alert = rate > 0 ? clamp01(k.alert + rate * dt) : Math.max(0, k.alert - dt * 0.6);
      const sees = share > 0 && rate > 0 && k.alert > (k.sees ? 0.3 : 0.6);
      if (sees) {
        k.own = sighting(tick, k.position, s, k.rng.range(-1, 1));
        k.seenTick = tick;
        if (tick % 240 < 12) this.net.report(tick, k.own, null);
      }
      k.sees = sees;
    }
  }

  private noticed(u: Unit, eye: V3): void {
    const { tick } = this;
    const first = !u.own || tick - u.seenTick > secs(6);
    // Somebody who has just turned round to running steps does not wonder what this is.
    const calm = this.net.alarm === 'quiet' && tick > u.startled + secs(2);
    u.readyAt = tick + secs(this.rules.reaction * (calm ? 1.8 : dist(eye, this.subject.com) < 8 ? 0.6 : 1) * u.rng.range(0.8, 1.3));
    if (!first) return;
    // Somebody who is far away has time to lift an arm, and that is how the runner learns of it.
    u.act('point', dist(eye, this.subject.com) < 14 ? 0.6 : u.kind === 'warden' ? 1.9 : 0.9);
    this.events.push({ type: 'notice', tick, unit: u.id, how: 'sight', at: { ...eye } });
    this.score.seen();
    if (!this.seenBefore) {
      this.seenBefore = true;
      this.speech.say(tick, 'first_sighting', 'handler', ['any'], () => true);
    }
    if (u.kind === 'marksman') return;
    const up = this.subject.com.y - u.com.y;
    const roof = this.subject.com.y > this.streetY(this.subject.com) + 5;
    const lines: Record<string, string[]> = {
      w1: [...(roof && up > 2 ? ['w1a'] : []), 'w1b'],
      w2: [...(up > 2 ? ['w2a'] : []), 'w2b'],
      w3: ['w3a'],
      i1: ['i1a'],
      i2: Math.abs(up) < 1 && dist(u.com, this.subject.com) < 30 ? ['i2a'] : [],
    };
    if (!this.rules.quiet || u.kind === 'warden') this.speech.say(tick, 'spot', u, lines[u.voice] ?? [], () => u.sees);
  }

  /** The scope flashes when it points at the runner and the sun is on it. */
  private glint(u: Unit): number {
    const to = norm(sub(this.subject.com, u.eye));
    const at = dot(to, u.gaze);
    const half = norm({ x: to.x + SUN.x, y: to.y + SUN.y, z: to.z + SUN.z });
    return u.share > 0 && at > 0.9 ? clamp01(0.35 + 0.65 * Math.max(0, dot(half, u.gaze)) ** 6) : 0;
  }

  private listen(noises: readonly Noise[], signs: readonly V3[]): void {
    const { tick } = this;
    for (const at of signs) {
      // Pigeons going up are news, unless a colleague is standing there.
      for (const u of this.units) {
        if (!u.able || u.sees || dist(u.eye, at) > 90 || this.units.some((o) => o !== u && o.present && distH(o.com, at) < 9)) continue;
        if (!this.world.clear(u.eye, { ...at, y: at.y + 1.5 })) continue;
        this.hears(u, { at: { ...at, y: at.y + 1 }, velocity: v3(), tick, error: 6, source: 'sign' }, 'birds', 0.35);
      }
    }
    for (const n of noises) {
      if (n.range < 3) continue;
      for (const u of this.units) {
        if (!u.able || u.sees || Math.abs(u.com.x - n.at.x) > n.range || Math.abs(u.com.z - n.at.z) > n.range) continue;
        const h = hearing(this.world, u.eye, n);
        if (!h || h.level < 0.12) continue;
        // Footsteps on a roof are ordinary until somebody is looking for footsteps, or they come running up from behind.
        const close = dist(u.eye, n.at) < 8;
        if (!n.plain && this.net.alarm === 'quiet' && h.level < 0.55 && !close) continue;
        if (close && n.range > 5) u.startle(tick, n.at);
        const e = h.error;
        const at = { x: n.at.x + u.rng.range(-e, e), y: n.at.y + 0.98, z: n.at.z + u.rng.range(-e, e) };
        this.hears(u, { at, velocity: v3(), tick, error: e, source: 'sound' }, 'sound', h.level);
      }
    }
  }
  private hears(u: Unit, track: NonNullable<Unit['own']>, how: 'sound' | 'birds', level: number): void {
    // A fresh sighting beats a sound.
    if (u.own && u.own.source === 'sight' && this.tick - u.own.tick < secs(2)) return;
    const known = u.own !== null && this.tick - u.own.tick < secs(3);
    u.own = track;
    u.alert = Math.max(u.alert, level * 0.5);
    if (known) return;
    this.events.push({ type: 'notice', tick: this.tick, unit: u.id, how, at: { ...track.at } });
    if (this.net.alarm !== 'quiet' && this.tick - u.spokeAt > secs(4)) {
      u.spokeAt = this.tick;
      this.net.report(this.tick, track, u);
    }
  }

  // Bodies -----------------------------------------------------------------------------------------------------------

  private move(): void {
    const { tick } = this;
    for (const u of this.units) {
      if (u.inside && tick >= u.inside.until && !this.crowded(this.map.grid.at(u.inside.exit), 0.8)) u.emerge(tick);
      if ((tick + u.id * 7) % 18 === 0) {
        u.afoot = u.kind === 'warden' && this.low({ ...u.com, y: u.com.y - BODY.stand });
        // On a long open street the fresh one gains on the tired one, slowly enough to be heard coming.
        u.stride = this.ground === 'mole' ? 0.9 : u.afoot ? 1.25 : this.ground === 'street' && this.exposed > 15 ? 1.12 : 1;
        think(this, u);
      }
      u.step(tick, control(this, u), this.events);
      if (u.refused === tick) this.speech.say(tick, 'gap', u, u.kind === 'interceptor' ? [u.voice === 'i1' ? 'i1a' : 'i2a'] : [], () => u.able);
      if (u.gesture === 'refuse' && u.kind === 'warden' && u.refused === tick) this.speech.say(tick, 'stairs', u, [`${u.voice}a`], () => u.able);
    }
    const waiting = this.units.filter((u) => u.wantsWay && u.able && !u.driver.crossing && !u.driver.caught && u.player.mode === 'ground');
    const next = waiting.find((u) => u.id > this.planTurn) ?? waiting[0];
    if (!next) return;
    this.planTurn = next.id;
    next.plan(tick, (l) => this.things.foam.length > 0 && (this.things.foamed(this.map.grid.at(l.from)) || this.things.foamed(this.map.grid.at(l.to))));
  }

  private movers(): Mover[] {
    const out: Mover[] = [{ com: this.player.position, velocity: this.player.velocity, runner: true }];
    for (const u of this.units) if (u.present && u.state === 'up' && !u.out) out.push({ com: u.player.position, velocity: u.player.velocity, runner: false });
    return out;
  }

  holderOf(id: number): Hold | undefined {
    return this.holds.find((h) => h.by === id && h.kind === 'grab');
  }

  /** Hands go out for the runner. A quarter of a second later they close, on cloth or on air. */
  grab(u: Unit): boolean {
    if (this.outcome || this.holds.filter((h) => h.kind === 'grab').length >= 2) return false;
    if (this.freed && this.holds.length === 0 && this.tick - this.freed.tick < secs(this.rules.grace)) return false;
    u.busy = 0.9;
    u.act('reach', 0.55);
    this.reaches.push({ unit: u, due: this.tick + 32 });
    return true;
  }
  private close(): void {
    for (let i = this.reaches.length - 1; i >= 0; i--) {
      const r = this.reaches[i]!;
      if (r.due > this.tick) continue;
      this.reaches.splice(i, 1);
      const { unit: u } = r;
      if (!u.able || u.stagger > 0 || this.seize(u) || this.outcome) continue;
      // The hand closes on air and the body goes after it.
      const p = this.player;
      const d = dist(u.com, p.position);
      if (d < 3 && lenH(p.velocity) > 3.5) u.shake(mul(norm(sub(p.position, u.com)), 1.3), 0.5, null, this.tick, this.events);
    }
  }
  /** They miss somebody who is fast, low, upside down or no longer there. */
  private seize(u: Unit): boolean {
    const p = this.player;
    if (this.outcome || this.holds.filter((h) => h.kind === 'grab').length >= 2 || this.holderOf(u.id)) return false;
    if (dist(u.com, p.position) > 1.35) return false;
    const rel = len(sub(p.velocity, u.velocity));
    const slippery = p.mode === 'slide' || p.verb === 'roll' ? 0.85 : p.mode === 'air' || p.mode === 'path' ? 0.5 : 0;
    // Nobody misses somebody who stands there. Speed is what saves a runner.
    // But an arm that waits for somebody on rails can time them. A step to the side is enough to spoil it.
    const timed = clamp01(((this.subject.steady ?? 0) - 1) / 1.5);
    const chance = clamp(1.25 - rel * 0.155 * (1 - 0.5 * timed) - slippery, 0.04, 1) * (rel < 1.6 ? 1 : 0.7 + 0.3 * u.breath);
    if (u.rng.next() > chance) return false;
    const at = mad(p.position, v3(0, 1, 0), 0.3);
    this.holds.push(new Hold(u.id, 'grab', at, (u.kind === 'interceptor' ? 1 : 0.8) * (0.6 + 0.4 * u.breath), this.view.yaw));
    this.events.push({ type: 'hold', tick: this.tick, kind: 'grab', by: u.id, phase: 'start', at });
    // The jerk turns the head a little towards whoever has hold: that is how one knows where they are.
    const turn = M.sin(yawOf(sub(u.com, p.position)) - this.view.yaw);
    this.gun.kick.yaw += 0.09 * turn;
    this.gun.kick.pitch -= 0.03;
    this.director.add(0.2);
    return true;
  }

  private struggle(input: InputFrame): void {
    if (this.outcome) return;
    const p = this.player;
    const jerk = this.jerk + (this.strikeAt === this.tick ? 0.12 : 0);
    this.jerk = 0;
    const stick = Math.min(1, Math.hypot(input.moveX, input.moveY));
    const f = yawDir(input.yaw);
    const r = yawRight(input.yaw);
    const wish = v3(f.x * input.moveY + r.x * input.moveX, 0, f.z * input.moveY + r.z * input.moveX);
    const hands = this.holds.filter((h) => h.kind === 'grab').length;
    for (let i = this.holds.length - 1; i >= 0; i--) {
      const h = this.holds[i]!;
      if (h.kind !== 'grab') continue;
      const u = this.units.find((x) => x.id === h.by);
      const drop = (phase: 'slip' | 'break'): void => {
        this.holds.splice(i, 1);
        this.freed = { tick: this.tick, yaw: h.before };
        this.events.push({ type: 'hold', tick: this.tick, kind: h.kind, by: h.by, phase, at: { ...h.at } });
      };
      if (!u || !u.able || u.stagger > 0 || dist(u.com, p.position) > 1.8) {
        drop('slip');
        if (u && !u.out) this.score.escaped();
        continue;
      }
      h.at = mad(p.position, v3(0, 1, 0), 0.3);
      const away = norm(v3(p.position.x - u.com.x, 0, p.position.z - u.com.z));
      this.pull = stick * (0.5 + 0.5 * dot(norm(wish), away));
      const end = h.step(this.rules, p, this.pull, jerk, input.yaw, hands - 1);
      if (end === 'break') {
        drop('break');
        this.score.escaped();
        // On the ground, unless there is no ground there. The hard ones keep their feet.
        const back = mul(away, -1);
        if (this.rules.director.merciless || this.rim(u.com, back, 1.2) || this.rim(u.com, back, 2.4)) u.shake(mad(mul(away, -1.9), v3(0, 1, 0), 0.3), 1.1, null, this.tick, this.events);
        else u.fall(mad(mul(back, 130), v3(0, 1, 0), 30), null, 1.5, false, this.tick, this.events);
        u.busy = 1.6;
        // A struggle that is won counts against everybody who holds on, and they go into whoever stands behind them.
        for (const o of this.holds) if (o.kind === 'grab') {
          o.secured = 0;
          o.blow(0.3);
        }
        for (const o of this.units) {
          if (o === u || !o.able || o.stagger > 0 || this.holderOf(o.id) || dist(o.com, u.com) > 1.9) continue;
          o.shake(mul(norm(v3(o.com.x - p.position.x, 0, o.com.z - p.position.z)), 1.2), 0.7, null, this.tick, this.events);
        }
      } else if (end === 'secured') {
        this.events.push({ type: 'hold', tick: this.tick, kind: h.kind, by: h.by, phase: 'secured', at: { ...h.at } });
        this.finish('caught');
        return;
      }
    }
  }

  /** A dive that met nothing ends on the ground. */
  missed(u: Unit): void {
    u.diving = 0;
    u.fall(mul(u.velocity, 12), null, 1.3 + u.rng.next() * 0.8, false, this.tick, this.events);
  }

  swing(u: Unit): void {
    this.swings.push({ unit: u, due: this.tick + 30 });
  }
  private swing_(): void {
    for (let i = this.swings.length - 1; i >= 0; i--) {
      const s = this.swings[i]!;
      if (s.due > this.tick) continue;
      this.swings.splice(i, 1);
      const { unit: u } = s;
      const p = this.player;
      const d = dist(u.com, p.position);
      if (!u.able || u.stagger > 0 || d > 1.55 || p.mode === 'slide' || p.verb === 'roll') continue;
      const dir = norm(sub(p.position, u.com));
      this.events.push({ type: 'strike', tick: this.tick, kind: 'baton', by: u.id, on: 'runner', at: { ...p.position }, impulse: mul(dir, 60) });
      p.push(mul(dir, 0.9));
      this.hurt(0.1, 'baton', u.rng.next() < 0.5 ? 'leftArm' : 'rightArm', u.com);
    }
  }

  /** A pursuer goes down through the runner's doing. */
  fell(u: Unit, impulse: V3, part: BodyPart | null, limp: number, out: boolean): void {
    const armed = u.weapon === 'handgun' && u.rounds > 0;
    if (armed && (out || u.rng.next() < 0.35)) {
      u.weapon = 'none';
      this.things.drop(u.com, u.rng.int(this.rules.found[0], this.rules.found[1]), u.player.yaw, this.events, this.tick);
    }
    u.awake = part !== 'head';
    u.fall(impulse, part, limp, out, this.tick, this.events);
    this.score.stats.takedowns++;
    if (u.awake) this.speech.say(this.tick, 'self_down', u, u.voice === 'w1' && out ? ['w1a'] : u.voice === 'i1' && part === 'leftLeg' && out ? ['i1a'] : u.voice === 'i2' ? ['i2a'] : [], () => u.state === 'limp');
  }

  // Arms -------------------------------------------------------------------------------------------------------------

  takeGun(rounds: number): void {
    const fresh = !this.gun.held;
    this.gun.take(rounds);
    this.events.push({ type: 'pickup', tick: this.tick, what: fresh ? 'handgun' : 'rounds', count: rounds });
    if (fresh) this.speech.say(this.tick, 'weapon', 'handler', ['any'], () => true);
  }

  /** `pulled` is a press of the attack button that found nobody within reach. */
  private arms(pulled: boolean, input: InputFrame): void {
    const p = this.player;
    if (this.outcome) return;
    // Nobody stops for a gun, and nobody has to be told how to take one.
    if (this.tick % 4 === 0) {
      const item = this.things.itemNear(p.position, 1.4);
      if (item) {
        this.things.remove(item);
        this.events.push({ type: 'item', tick: this.tick, item: item.id, phase: 'take', at: { ...item.position } });
        this.takeGun(item.rounds);
      }
    }
    const busy = (p.mode !== 'ground' && p.mode !== 'air' && p.mode !== 'slide') || this.holds.some((h) => h.kind === 'grab' && h.grip > 0.6);
    const shot = this.gun.step(p, { yaw: input.yaw, pitch: input.pitch }, pulled, this.suppression, busy);
    if (pulled && !this.gun.held && !busy && this.tick >= this.handsReady) {
      // A blow at the air is still an answer.
      this.handsReady = this.tick + 40;
      const reach = mad(p.eye, v3(-M.sin(input.yaw), -0.12, -M.cos(input.yaw)), 0.8);
      this.events.push({ type: 'strike', tick: this.tick, kind: 'punch', by: 'runner', on: null, at: reach, impulse: v3() });
    }
    if (!shot) return;
    this.score.stats.shotsFired++;
    const dir = this.steer(shot.muzzle, v3(-M.sin(shot.yaw) * M.cos(shot.pitch), M.sin(shot.pitch), -M.cos(shot.yaw) * M.cos(shot.pitch)));
    const flight = shoot(this.world, this.targets(null), shot.muzzle, dir, this.rng);
    this.landed(flight, 'runner', 'handgun');
    this.director.add(0.12);
    // Everybody within earshot now knows where the runner is.
    this.listen([{ at: { ...p.position }, range: 170, tick: this.tick, plain: true }], []);
    const witness = this.units.filter((u) => u.able && dist(u.com, p.position) < 170).sort((a, b) => dist(a.com, p.position) - dist(b.com, p.position) || a.id - b.id)[0];
    if (witness?.own) this.net.report(this.tick, { ...witness.own, shot: true }, witness);
    for (const u of this.units) {
      if (!u.able) continue;
      const near = passes(flight.path, u.eye).distance;
      const facing = u.kind === 'warden' && near < 2.2;
      if (facing || near < 0.9) {
        u.duck = Math.max(u.duck, u.rng.range(1, 2.4) * (1.3 - u.nerve));
        u.act('duck', u.duck);
        u.aimT = 0;
        this.events.push({ type: 'reaction', tick: this.tick, unit: u.id, kind: 'flinch', at: { ...u.com }, impulse: v3(), part: null });
        // An old man with a clerk's gun on him, no colleague near, and nothing to win.
        if (u.kind === 'warden' && dist(u.com, p.position) < 9 && u.rng.next() < 0.5 - u.nerve) this.surrender(u);
      }
    }
  }

  /** A round meant for somebody goes to them: whoever is nearest to the line of the barrel, within a few degrees, takes it in the chest. */
  private steer(from: V3, dir: V3): V3 {
    let best = 0.992;
    let out = dir;
    for (const u of this.units) {
      if (!u.able) continue;
      const chest = { ...u.com, y: u.com.y + 0.25 };
      const to = norm(sub(chest, from));
      const near = dot(to, dir);
      if (near > best && this.world.clear(from, chest)) [best, out] = [near, to];
    }
    return out;
  }

  /** The last place with room around it, for a fall that is not the end. */
  private foothold: { at: V3; yaw: number } | null = null;
  /** Health that a fall costs. */
  private static readonly TOLL = 0.34;

  /** Remembers where the runner stood safely, and brings them back there when they fall to what would be their death. */
  private setBack(): void {
    const { player: p } = this;
    if (this.outcome) return;
    if (p.mode === 'ground' && this.tick % 12 === 0 && this.holds.length === 0) {
      const { grid } = this.map;
      const c = grid.near({ ...p.position, y: p.position.y - BODY.stand }, 0.5, 0.5, 0.5);
      if (c >= 0 && grid.room[c]! >= 2) this.foothold = { at: grid.at(c), yaw: this.view.yaw };
    }
    const { foothold } = this;
    // The sea ends a fall as well as a street does, and there is nothing to see below it.
    const lost = p.position.y < SEA;
    if (!foothold || (!p.dead && !lost && p.velocity.y > -FALL.fatal - 0.5)) return;
    const cost = this.rules.alone ? 0 : Hunt.TOLL;
    if (this.runnerHealth.value <= cost) {
      // This one is the end, and it ends on the ground.
      if (p.dead || lost) this.hurt(1, 'fall', null, p.position);
      return;
    }
    if (cost) this.hurt(cost, 'fall', null, p.position);
    p.place(foothold.at, foothold.yaw);
    this.holds.length = 0;
    this.events.push({ type: 'setback', tick: this.tick, at: { ...foothold.at }, yaw: foothold.yaw });
  }

  private surrender(u: Unit): void {
    if (u.weapon === 'handgun' && u.rounds > 0) this.things.drop(mad(u.com, yawDir(u.player.yaw), 0.8), u.rng.int(this.rules.found[0], this.rules.found[1]), u.player.yaw, this.events, this.tick);
    u.weapon = 'none';
    u.out = true;
    u.intent = 'out';
    u.act('surrender', 1e6);
    u.halt();
    this.events.push({ type: 'reaction', tick: this.tick, unit: u.id, kind: 'surrender', at: { ...u.com }, impulse: v3(), part: null });
  }

  private targets(except: Unit | null): Target[] {
    const out: Target[] = [];
    for (const u of this.units) {
      if (u === except || !u.present || (u.out && u.state === 'limp')) continue;
      out.push({ id: u.id, capsules: silhouette(u.com, u.player.yaw, u.player.stature, u.state === 'limp') });
    }
    for (const k of this.kestrels) if (k.flying) out.push({ id: -k.id, capsules: [{ a: k.position, b: k.position, r: 0.3, part: 'chest' }] });
    return out;
  }
  private runnerTarget(): Target {
    const p = this.player;
    return { id: 'runner', capsules: silhouette(p.position, p.yaw, p.mode === 'slide' ? 0.5 : p.stature, p.mode === 'slide' || p.verb === 'roll') };
  }

  private landed(f: Flight, by: number | 'runner', weapon: 'handgun' | 'rifle'): void {
    const { tick } = this;
    this.events.push({ type: 'shot', tick, by, weapon, path: f.path });
    for (const m of f.marks) this.events.push({ type: 'impact', tick, kind: m.kind, at: m.at, normal: m.normal, surface: m.surface, energy: m.energy });
    this.things.shotAt(f.path, this.events, tick);
    for (const s of f.strikes) {
      if (s.id === 'runner') continue;
      if (s.id < 0) {
        this.kestrels.find((k) => k.id === -(s.id as number))?.strike(mul(s.dir, 14), 0.6 * s.energy, tick, this.events);
        continue;
      }
      const u = this.units.find((x) => x.id === s.id);
      if (!u) continue;
      const impulse = mul(s.dir, 26 * s.energy);
      this.events.push({ type: 'wounded', tick, unit: u.id, part: s.part, at: s.at, impulse });
      u.wound = s.part;
      if (s.part === 'leftArm' || s.part === 'rightArm') {
        if (u.weapon === 'handgun') this.things.drop(u.com, Math.max(1, Math.min(u.rounds, this.rules.found[1])), u.player.yaw, this.events, tick);
        if (u.weapon !== 'none') u.weapon = 'none';
        u.shake(mul(s.dir, 0.9), 1.2, s.part, tick, this.events);
        if (u.kind === 'warden' && u.rng.next() > u.nerve) this.surrender(u);
      } else this.fell(u, mad(impulse, v3(0, -1, 0), 40), s.part, 9, true);
    }
  }

  gunFree(u: Unit): boolean {
    if (!this.director.allows('gun')) return false;
    let n = 0;
    for (const o of this.units) if (o !== u && o.able && o.intent === 'shoot') n++;
    return n < this.rules.guns;
  }

  /** One round from a warden. `wide` rounds are meant to be heard, not felt. */
  fire(u: Unit, aim: V3, error: number, wide: boolean): void {
    const eye = mad(u.eye, yawDir(u.player.yaw), 0.45);
    eye.y -= 0.12;
    let at = aim;
    if (wide) {
      const side = norm(v3(-(aim.z - eye.z), 0, aim.x - eye.x));
      at = mad(mad(aim, side, u.rng.range(0.75, 1.7) * (u.rng.next() < 0.5 ? -1 : 1)), v3(0, 1, 0), u.rng.range(0.1, 0.7));
    }
    this.shot(u, eye, at, wide ? error * 0.4 : error, 'handgun', this.rules.round);
  }
  rifle(u: Unit, at: V3): void {
    this.shot(u, mad(u.eye, u.gaze, 0.6), at, 0.0022, 'rifle', this.rules.round * 1.6);
  }

  private shot(u: Unit, from: V3, at: V3, error: number, weapon: 'handgun' | 'rifle', harm: number): void {
    const d = norm(sub(at, from));
    // Two sums of two: close enough to a bell curve and cheap to replay.
    const a = (u.rng.next() + u.rng.next() - 1) * 1.6 * error;
    const b = (u.rng.next() + u.rng.next() - 1) * 1.6 * error;
    const side = norm(v3(-d.z, 0, d.x));
    const dir = norm(mad(mad(d, side, a), v3(0, 1, 0), b));
    const target = this.runnerTarget();
    const f = shoot(this.world, [...this.targets(u), target], from, dir, this.rng, 260);
    this.landed(f, u.id, weapon);
    this.score.stats.shotsAtRunner++;
    this.lastShotAt = this.tick;
    this.listen([{ at: { ...u.com }, range: 150, tick: this.tick, plain: false }], []);
    const hit = f.strikes.find((s) => s.id === 'runner');
    if (hit) {
      this.score.stats.hitsOnRunner++;
      this.player.push(mul(hit.dir, 0.9 * hit.energy));
      // One round never ends a healthy run.
      const harmed = Math.min(harm * PART[hit.part] * hit.energy, this.runnerHealth.value > 0.55 ? this.runnerHealth.value - 0.08 : 2);
      this.hurt(harmed, 'round', hit.part, u.com);
      return;
    }
    const near = passes(f.path, this.player.eye);
    if (near.distance > 3) return;
    this.speech.say(this.tick, 'shot_at', 'handler', ['any'], () => this.tick - this.lastShotAt < secs(3));
    if (near.distance > 2.2) return;
    this.suppression = clamp01(this.suppression + 0.4 * (1 - near.distance / 2.2));
    this.events.push({ type: 'whiz', tick: this.tick, at: near.at, distance: near.distance });
    this.score.whiz();
    this.director.add(0.07);
  }

  launch(u: Unit, at: V3): void {
    const from = mad(u.eye, yawDir(yawOf(sub(at, u.com))), 0.6);
    this.things.launchFoam(from, at, this.events, this.tick);
    this.foamReady = this.tick + secs(16);
    this.speech.say(this.tick, 'foam_out', u, u.voice === 'w1' || u.voice === 'w3' ? ['w1a'] : [], () => this.things.foam.length > 0);
    if (dist(at, this.player.position) < 15) this.speech.say(this.tick, 'foam', 'handler', ['any'], () => this.things.foam.length > 0);
  }

  hurt(amount: number, cause: 'round' | 'baton' | 'shock' | 'fall' | 'tackle', part: BodyPart | null, from: V3): void {
    if (this.outcome) return;
    this.runnerHealth.hurt(amount);
    this.score.stats.damageTaken += amount;
    this.lastHurtAt = this.tick;
    this.director.add(amount * 0.6);
    this.events.push({ type: 'hurt', tick: this.tick, amount, cause, part, from: { ...from } });
    if (this.runnerHealth.dead) this.finish(cause === 'round' ? 'shot' : cause === 'fall' ? 'fell' : 'caught');
  }

  // Air --------------------------------------------------------------------------------------------------------------

  launchKestrel(at: V3): void {
    const k = new Kestrel(this.nextId++, this.world, this.rng.fork(), at, { ...(this.net.track?.at ?? this.goal.position), y: this.player.position.y + 9 });
    this.kestrels.push(k);
    this.events.push({ type: 'kestrel', tick: this.tick, kestrel: k.id, what: 'launch', at });
    this.events.push({ type: 'arrive', tick: this.tick, unit: k.id, kind: 'kestrel', how: 'launch', at });
    this.speech.say(this.tick, 'kestrel_radio', 'kp', ['up'], () => k.flying);
  }

  private fly(): void {
    const p = this.player;
    for (const k of this.kestrels) {
      // Never without the call that goes before it.
      const may = !this.outcome && this.director.allows('tether') && this.runnerHealth.value > 0.3 && this.speech.ready('kestrel_radio', this.tick);
      const roof = p.position.y - 1;
      k.resting = this.net.hold;
      const word = k.step(this.tick, this.net.track, may, roof, (from, dir) => {
        const to = sub(p.position, from);
        const along = dot(to, dir);
        return along > 0 && len(sub(to, mul(dir, along))) < 0.55 ? { ...p.position } : null;
      }, this.events);
      if (word) this.speech.say(this.tick, 'kestrel_radio', 'kp', [word], () => (word === 'down' ? !k.flying : k.flying));
      if (word === 'track') this.speech.say(this.tick, 'drone', 'handler', ['any'], () => k.sees);
      if (word === 'down') {
        // Five minutes, as he says.
        this.kestrelReady = this.tick + secs(300);
        this.score.escaped();
      }
      const held = k.tether?.held ? k.tether : null;
      let hold = this.holds.find((h) => h.kind === 'tether' && h.by === k.id);
      if (held && !hold) {
        hold = new Hold(k.id, 'tether', { ...p.position }, 1);
        this.holds.push(hold);
        this.events.push({ type: 'hold', tick: this.tick, kind: 'tether', by: k.id, phase: 'start', at: { ...p.position } });
      }
      if (!hold) continue;
      const free = (phase: 'break' | 'slip'): void => {
        this.holds.splice(this.holds.indexOf(hold as Hold), 1);
        this.events.push({ type: 'hold', tick: this.tick, kind: 'tether', by: k.id, phase, at: { ...p.position } });
        this.score.escaped();
      };
      const pull = k.haul(this.tick, p.position, p.velocity, this.events);
      if (!pull || !k.flying) {
        free('break');
        continue;
      }
      // Tearing the hook out by hand works too, if the hands are free.
      if (this.strikeAt === this.tick) hold.grip -= 0.28 * (0.5 + 0.5 * p.condition);
      if (hold.grip <= 0) {
        k.release(this.tick, this.events, null);
        free('break');
        continue;
      }
      // The machine lets out cable rather than pull somebody off a roof.
      const drag = lenH(pull);
      if (p.mode !== 'ground' || drag < 1e-6 || !this.rim(p.position, mul(v3(pull.x, 0, pull.z), 1 / drag))) p.push(pull);
      hold.at = { ...p.position };
      hold.grip = Math.min(hold.grip, 1 - (k.tether?.strain ?? 0));
      if (k.tether && k.tether.charge >= 1) {
        k.tether.charge = 0;
        this.hurt(0.09, 'shock', 'chest', k.position);
      }
    }
  }

  // Questions that minds ask about the world -------------------------------------------------------------------------

  /** Whether the runner could see a person standing at `ground`. For arrivals and departures only. */
  shown(ground: V3): boolean {
    const eye = this.player.eye;
    if (dist(eye, ground) > 420) return false;
    return [0.3, 1.1, 1.75].some((h) => this.world.clear(eye, { ...ground, y: ground.y + h }));
  }
  crowded(at: V3, r: number): boolean {
    return distH(at, this.player.position) < r || this.units.some((u) => u.present && !u.out && distH(at, u.com) < r && Math.abs(u.com.y - 0.98 - at.y) < 2);
  }
  stairNear(p: V3, r: number): boolean {
    return this.doorPoints.some((d) => distH(d, p) < r && Math.abs(d.y - p.y + 0.98) < 4);
  }
  /** Something tall enough to hide behind within a few steps. */
  plantNear(p: V3): boolean {
    for (const d of [v3(1, 0, 0), v3(-1, 0, 0), v3(0, 0, 1), v3(0, 0, -1)]) {
      const hit = this.world.raycast({ ...p, y: p.y + 0.35 }, d, 4.5);
      if (hit && Math.abs(hit.face.y) < 0.3) return true;
    }
    return false;
  }
  atEdge(p: V3): boolean {
    const c = this.map.locate(p);
    return c >= 0 && this.map.grid.room[c]! <= 2;
  }
  someoneBehind(u: Unit): boolean {
    return this.units.some((o) => o !== u && o.able && o.order?.kind === 'press');
  }
  colleagueInLine(u: Unit, at: V3): boolean {
    const from = u.eye;
    const dir = norm(sub(at, from));
    const far = dist(at, from) + 6;
    return this.units.some((o) => {
      if (o === u || !o.present || o.state !== 'up') return false;
      const to = sub(o.com, from);
      const along = dot(to, dir);
      return along > 0.5 && along < far && len(sub(to, mul(dir, along))) < 0.9;
    });
  }
  /** An occupied window behind the runner. Nobody wants to be the one who shot through it. */
  windowBehind(from: V3, at: V3): boolean {
    const hit = this.world.raycast(at, norm(sub(at, from)), 40);
    return hit !== null && surfaceProps(hit.surface).class === 'glass' && Math.abs(hit.face.y) < 0.4;
  }

  /** A cell a few steps from here, on the same ground, from which `p` can be seen best. −1 to stay. */
  vantage(u: Unit, p: V3): number {
    const { grid } = this.map;
    const from = this.map.locate(u.com);
    if (from < 0) return -1;
    let best = -1;
    const blind = !this.world.clear(u.eye, p);
    let value = blind ? 1e9 : distH(u.com, p) - 4;
    let edge = -1;
    let near = distH(u.com, p) - 1;
    for (let i = 0; i < 8; i++) {
      const way = yawDir((i * Math.PI) / 4);
      for (const far of [2, 4, 9]) {
        const c = grid.near(mad(grid.at(from), way, far), 0.6, 0.5, 0.5);
        if (c < 0 || grid.room[c]! < 1 || !grid.straight(from, c)) break;
        const at = grid.at(c);
        const d = distH(at, p);
        if (d < near) [near, edge] = [d, c];
        if (d >= value || d < 7 || !this.world.clear({ ...at, y: at.y + 1.6 }, p)) continue;
        value = d;
        best = c;
      }
    }
    // Nothing to be seen from anywhere around here: as near as the roof goes.
    return best < 0 && blind ? edge : best;
  }

  /** A high place with a long view over the way ahead of where the runner is believed to be. */
  perchNear(u: Unit): number {
    const { grid } = this.map;
    const track = this.net.track?.at ?? this.goal.position;
    const to = norm(v3(this.goal.position.x - track.x, 0, this.goal.position.z - track.z));
    const watch = [mad(track, to, 35), mad(track, to, 70), mad(track, to, 105)].map((p) => ({ ...p, y: p.y + 1 }));
    const from = this.map.locate(u.com);
    if (from < 0) return -1;
    const flood = this.map.flood(from, u.mover, 30);
    let best = -1;
    let value = -Infinity;
    for (let i = 0; i < flood.order.length; i += Math.max(1, Math.floor(flood.order.length / 70))) {
      const cell = this.map.rep[flood.order[i]!]!;
      const at = grid.at(cell);
      const d = distH(at, track);
      if (!grid.sky[cell] || d < 55 || at.y < track.y - 4) continue;
      const eye = { ...at, y: at.y + 1.1 };
      const views = watch.filter((w) => this.world.clear(eye, w)).length;
      const v = views * 1.5 + (at.y - track.y) * 0.08 - Math.abs(d - 110) * 0.006 - flood.time[flood.order[i]!]! * 0.02;
      if (v > value) {
        value = v;
        best = cell;
      }
    }
    return best;
  }

  /** Small true things that idle people say when somebody could overhear them. */
  ambient(u: Unit): void {
    if (this.net.alarm !== 'quiet' || u.intent !== 'post') return;
    const d = dist(u.com, this.player.position);
    if (d > 25) return;
    const idle = (): boolean => u.intent === 'post' && u.able;
    if (d < 14) {
      const lines = u.voice === 'w1' ? ['w1a'] : u.voice === 'w2' && this.stairNear(u.com, 12) ? ['w2a'] : [];
      if (this.speech.say(this.tick, 'patrol', u, lines, idle)) return;
    }
    this.speech.say(this.tick, 'doors_ambient', u, [this.rng.pick(['a', 'b', 'c'])], idle);
  }

  // People come and go -----------------------------------------------------------------------------------------------

  join(kind: HumanKind, cell: number, how: 'stair' | 'van' | 'post', foam: number, yaw?: number): Unit {
    const list = this.voices[kind];
    const voice = list[this.units.filter((u) => u.kind === kind).length % list.length]!;
    const at = this.map.grid.at(cell);
    const u = new Unit(this.nextId++, kind, voice, this.world, this.map, this.rng.fork(), cell, yaw ?? (how === 'post' ? this.rng.range(-3, 3) : yawOf(sub(this.player.position, at))));
    u.foam = foam;
    u.createdAt = this.tick;
    this.units.push(u);
    if (this.tick > 1) this.events.push({ type: 'arrive', tick: this.tick, unit: u.id, kind, how, at });
    return u;
  }
  dismiss(u: Unit): void {
    this.units.splice(this.units.indexOf(u), 1);
    this.net.forget(u);
    this.events.push({ type: 'leave', tick: this.tick, unit: u.id, at: { ...u.com } });
  }

  // The run ----------------------------------------------------------------------------------------------------------

  beat(beat: Extract<HuntEvent, { type: 'story' }>['beat']): void {
    this.events.push({ type: 'story', tick: this.tick, beat, act: this.act });
  }

  finish(outcome: Outcome): void {
    if (this.outcome) return;
    this.outcome = outcome;
    this.holds.length = outcome === 'caught' ? Math.min(1, this.holds.length) : 0;
    this.events.push({ type: 'outcome', tick: this.tick, outcome });
    if (outcome === 'caught' || outcome === 'shot') this.speech.say(this.tick, 'caught', 'controller', ['any'], () => true);
    if (outcome === 'fell') this.speech.say(this.tick, 'fell', 'handler', ['any'], () => true);
    if (outcome === 'too_late') this.speech.say(this.tick, 'too_late', 'pilot', ['any'], () => true);
  }

  /** Time slows for a breath, a few times in a whole run. */
  moment(kind: 'catch' | 'final-jump'): void {
    const m = this.moments;
    if (this.outcome || this.slow) return;
    const last = kind === 'final-jump';
    if (!last && (m.count >= 3 || this.tick - m.last < secs(80))) return;
    m.count++;
    m.last = this.tick;
    const [scale, seconds] = kind === 'catch' ? [0.4, 0.6] : [0.3, 1.1];
    this.slow = { scale: scale!, from: this.tick, seconds: seconds! };
    this.slowT = 0;
    this.events.push({ type: 'moment', tick: this.tick, kind, scale: scale!, seconds: seconds! });
  }
  /** In real seconds: quick in, soft out. */
  get timeScale(): number {
    const s = this.slow;
    if (!s) return 1;
    const t = this.slowT;
    const k = clamp01(t / 0.07) * clamp01((s.seconds - t) / 0.25);
    return 1 - (1 - s.scale) * k;
  }

  private feel(input: InputFrame): void {
    const p = this.player;
    const { tick } = this;
    const v = lenH(p.velocity);
    if (this.slow) {
      this.slowT += DT / this.timeScale;
      if (this.slowT >= this.slow.seconds) this.slow = null;
    }
    this.suppression = Math.max(0, this.suppression - DT * 0.28);
    const calm = clamp01(1 - v / 6) * (this.holds.length > 0 ? 0 : 1);
    this.runnerHealth.step(p, calm, this.exposed > 2 && (this.ground === 'street' || this.ground === 'deck'));
    if (this.outcome) return;
    const seen = this.units.some((u) => u.sees) || this.kestrels.some((k) => k.sees);
    if (tick % 30 === 0) this.score.stats.highestAltitude = Math.max(this.score.stats.highestAltitude, p.position.y - this.streetY(p.position));
    this.score.step(p, seen, 0);
    this.unseenFor = seen ? 0 : this.unseenFor + DT;
    this.stillFor = v < 0.4 && Math.hypot(input.moveX, input.moveY) < 0.2 ? this.stillFor + DT : 0;
    if (tick % 60 !== 0 || !this.seenBefore) return;
    const hunting = this.net.alarm === 'pursuit' || this.net.alarm === 'search';
    if (hunting && this.unseenFor > 6 && this.unseenFor < 8) {
      this.score.lost();
      this.speech.say(tick, 'lost_them', 'handler', ['any'], () => this.unseenFor > 5);
    }
    if (hunting && this.unseenFor > 15) this.speech.say(tick, 'lost_sight', 'controller', ['any'], () => this.unseenFor > 14);
    if (this.stillFor > 12 && seen) this.speech.say(tick, 'standing_still', 'controller', ['any'], () => this.stillFor > 11);
    if (tick - this.lastShotAt < secs(5) && this.lastHurtAt < this.lastShotAt - secs(5)) this.speech.say(tick, 'regret_shots', 'controller', ['any'], () => this.lastHurtAt < this.lastShotAt - secs(4));
    const mk = this.units.find((u) => u.kind === 'marksman' && u.able && u.settled);
    if (mk?.laser) this.speech.say(tick, 'marksman', 'handler', ['any'], () => mk.laser !== null);
    else if (mk && mk.fired === 0 && dist(mk.com, p.position) < 160) this.speech.say(tick, 'marksman_near', 'controller', ['any'], () => mk.fired === 0 && mk.able);
  }

  /** Leaves the shared world as it was. Call before starting the next hunt in it. */
  dispose(): void {
    this.things.dispose();
  }

  // Outside view -----------------------------------------------------------------------------------------------------

  snapshot(): HuntSnapshot {
    const { things } = this;
    const exposure = Math.max(0, ...this.units.map((u) => (u.sees ? 1 : u.alert * 0.7)), ...this.kestrels.map((k) => (k.sees ? 1 : k.alert * 0.6)));
    const holds: HoldSnapshot[] = this.holds.map((h) => h.snapshot());
    return {
      tick: this.tick,
      seconds: this.seconds,
      timeScale: this.timeScale,
      act: this.act,
      alarm: this.net.alarm,
      goal: { site: this.goal.site, position: { ...this.goal.position } },
      helicopter: { ...this.helicopter },
      runner: {
        health: this.runnerHealth.value,
        regenDelay: this.runnerHealth.regenDelay,
        suppression: this.suppression,
        gun: this.gun.snapshot(),
        aimOffset: this.gun.aimOffset,
        kick: { ...this.gun.kick },
        holds,
        exposure,
      },
      units: this.units.filter((u) => u.present).map((u) => u.snapshot()),
      kestrels: this.kestrels.map((k) => k.snapshot()),
      foam: things.foam.map(({ id, phase, position, radius, full, time }) => ({ id, phase, position: { ...position }, radius, full, time: clamp01(time) })),
      items: things.items.map((i) => ({ ...i })),
      loose: things.loose.map(({ id, kind, position, velocity, spin, awake }) => ({ id, kind, position: { ...position }, velocity: { ...velocity }, spin, awake })),
      birds: things.birds.map((b) => ({ ...b })),
      panes: things.panes.map((p) => ({ ...p })),
      score: this.score.score(this.runnerHealth.value),
      stats: { ...this.score.stats, verbs: { ...this.score.stats.verbs } },
      outcome: this.outcome,
    };
  }
}

export const standingAt = (p: V3): V3 => ({ ...p, y: p.y + BODY.stand });
export type { UnitKind };
