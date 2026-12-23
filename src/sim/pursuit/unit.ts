import * as M from '../../core/exact';
import type { Rng } from '../../core/rng';
import { RagdollBody } from '../combat/ragdoll';
import type { CollisionWorld } from '../collision';
import { DT, NO_INPUT, type InputFrame } from '../contract';
import { Driver, FITNESS, type Stage } from '../nav/driver';
import type { NavMap } from '../nav/graph';
import { INTERCEPTOR, type Link, type Mover, WARDEN } from '../nav/links';
import { Player } from '../player';
import { BODY } from '../tuning';
import { clamp, clamp01, dist, distH, len, lenH, lerp, mad, norm, sub, v3, yawDir, yawOf, type V3 } from '../vec';
import type { BodyPart, Gesture, HumanKind, HuntEvent, Intent, UnitSnapshot, Voice } from './contract';
import type { Track } from './senses';

/** What an order means until the next one. Decided by the squad, carried out by the mind. */
export interface Order {
  kind: 'press' | 'hide' | 'flank' | 'cut' | 'cover' | 'watch' | 'search' | 'perch' | 'post' | 'leave';
  cell: number;
  /** Tick after which the order is stale. */
  until: number;
  since: number;
}

type Physical = 'up' | 'limp' | 'rising';

const LIMP_LEAST = 1.3;
const RISE = 0.95;

/** One person: a body run by the runner's own controller, lungs, nerves and a gun. Thinks elsewhere (mind.ts). */
export class Unit {
  player: Player;
  readonly driver = new Driver();
  readonly mover: Mover;
  intent: Intent = 'post';
  gesture: Gesture = 'none';
  gestureT = 0;
  private gestureFor = 0;

  /** 0 unaware .. 1 certain. */
  alert = 0;
  sees = false;
  /** Share of the runner's body in view at the last look. */
  share = 0;
  seenTick = -1e9;
  /** Seconds of unbroken sight. */
  watch = 0;
  /** Own knowledge, from own eyes and ears. */
  own: Track | null = null;
  gaze: V3;
  /** Where the hands point. */
  target: V3 | null = null;

  breath = 1;
  resting = 0;
  /** 0 timid .. 1 reckless. */
  readonly nerve: number;
  readonly pace: number;
  private readonly strength: number;

  order: Order | null = null;
  /** Where this unit stands on an ordinary day. */
  home: number;
  goal = -1;
  wantsWay = false;
  plannedAt = -1e9;
  arrived = false;
  noWay = 0;
  private readonly dreads = new Map<number, number>();
  private judged = -1;

  /** Inside a building until this tick, then out of the door at `exit`. */
  inside: { until: number; exit: number; since: number } | null = null;

  state: Physical = 'up';
  /** Finished with today: hurt, surrendered or gone. */
  out = false;
  /** Lies or sits, awake. */
  awake = true;
  ragdoll: RagdollBody | null = null;
  private limpFor = 0;
  private riseT = 0;
  wound: BodyPart | null = null;
  hits = 0;
  impulse: V3 = v3();
  stagger = 0;

  weapon: UnitSnapshot['weapon'];
  rounds = 8;
  magazines = 1;
  foam = 0;
  /** Seconds until the hands are free for the next thing. */
  busy = 0;
  reloading = 0;
  aimT = 0;
  fired = 0;
  warnedAt = -1e9;
  fireAt = 0;
  duck = 0;
  /** A warden on the pavement, where they walk every day. */
  afoot = false;
  /** What the ground does to the pace: quicker on the pavement, slower than a runner without kit along two hundred metres of mole. */
  stride = 1;
  /** Seconds left of stepping back from somebody who comes running. */
  recoil = 0;
  /** When running steps close by last made this one jump. */
  startled = -1e9;
  /** Next time somebody who stands and watches looks for a better place. */
  shiftAt = 0;
  /** Next time the hands may say something. */
  signAt = 0;
  /** Laser, for marksmen. */
  laser: { from: V3; to: V3; lock: number } | null = null;
  glint = 0;
  readyAt = 0;
  settled = false;

  spokeAt = -1e9;
  helping: Unit | null = null;
  helped = false;
  lookAt: V3 | null = null;
  tackleReady = 0;
  /** Set during a dive at the runner. */
  diving = 0;
  createdAt = 0;
  stuckSince = 0;
  private readonly seedStep: { n: number } = { n: 0 };

  constructor(
    readonly id: number,
    readonly kind: HumanKind,
    readonly voice: Voice,
    private readonly world: CollisionWorld,
    private readonly map: NavMap,
    readonly rng: Rng,
    cell: number,
    yaw: number,
  ) {
    this.mover = kind === 'warden' ? WARDEN : INTERCEPTOR;
    const fit = FITNESS[this.mover];
    // Nobody is average.
    this.pace = fit.pace * rng.range(0.92, 1.04) * (voice === 'w1' ? 0.88 : 1);
    this.strength = fit.condition * rng.range(0.95, 1.05);
    this.nerve = voice === 'w1' ? 0.2 : voice === 'w3' ? 0.35 : rng.range(0.35, 0.9);
    this.weapon = kind === 'warden' ? 'handgun' : kind === 'marksman' ? 'rifle' : 'baton';
    this.home = cell;
    this.player = this.body(map.grid.at(cell), yaw);
    this.gaze = yawDir(yaw);
  }

  private body(at: V3, yaw: number): Player {
    const p = new Player(this.world, { at, yaw, seed: this.id * 977 + this.seedStep.n++ });
    p.condition = this.strength;
    this.driver.face(yaw);
    return p;
  }

  get com(): V3 {
    return this.ragdoll && this.state === 'limp' ? this.ragdoll.pelvis : this.player.position;
  }
  get eye(): V3 {
    return this.ragdoll && this.state === 'limp' ? this.ragdoll.point(2) : this.player.eye;
  }
  get velocity(): V3 {
    return this.ragdoll && this.state === 'limp' ? this.ragdoll.velocity : this.player.velocity;
  }
  /** In the open, on the feet and able to act. */
  get able(): boolean {
    return !this.out && this.state === 'up' && !this.inside;
  }
  get present(): boolean {
    return !this.inside;
  }

  act(g: Gesture, seconds: number): void {
    if (this.gesture !== g) this.gestureT = 0;
    this.gesture = g;
    this.gestureFor = seconds;
  }

  /** Fear of one link, in seconds of detour that seem worth avoiding it. */
  readonly dread = (link: number): number => this.dreads.get(link) ?? 0;
  fear(link: number, seconds: number): void {
    this.dreads.set(link, (this.dreads.get(link) ?? 0) + seconds);
  }

  /** Asks for a way to a cell. The way itself is worked out when it is this unit's turn. */
  goTo(cell: number): void {
    if (cell < 0) return;
    if (cell !== this.goal) this.arrived = false;
    this.goal = cell;
    this.wantsWay = true;
  }
  /** Straight at a point nearby without planning, as anyone would. */
  goStraight(p: V3): void {
    this.goal = -1;
    this.wantsWay = false;
    this.arrived = false;
    const s = this.driver.stage;
    if (s && !s.cross && this.driver.way.length === 1) {
      (s as Stage).at = p;
      return;
    }
    if (!this.driver.crossing) this.driver.follow([{ at: p, cross: null }]);
  }
  /** Running steps close by: head and shoulders come round before anybody has thought. */
  startle(tick: number, at: V3): void {
    if (tick - this.startled < 360 || !this.able || this.sees || this.stagger > 0) return;
    this.startled = tick;
    this.lookAt = { ...at, y: at.y + 1.3 };
    if (!this.driver.crossing) this.halt();
  }
  halt(): void {
    this.goal = -1;
    this.wantsWay = false;
    if (!this.driver.crossing) this.driver.follow([]);
  }

  /** Works out the way. Returns false when there is none. */
  plan(tick: number, foamed: (link: Link) => boolean): boolean {
    this.wantsWay = false;
    this.plannedAt = tick;
    const from = this.map.locate(this.player.position, this.driver.crossed);
    const { links } = this.map;
    const way = this.map.way(from, this.goal, this.mover, (i) => this.dread(i) + (foamed(links[i]!) ? 60 : 0));
    this.judged = -1;
    if (!way) {
      this.noWay++;
      this.goal = -1;
      return false;
    }
    this.noWay = 0;
    this.whole = way.done;
    this.driver.follow(way.stages, this.player.position);
    if (way.stages.length === 0) this.arrived = true;
    return true;
  }
  private whole = true;

  // Body -----------------------------------------------------------------------------------------------------------

  /** Loses the footing. `limp` seconds on the ground, or for good when `out`. */
  fall(impulse: V3, part: BodyPart | null, limp: number, out: boolean, tick: number, events: HuntEvent[]): void {
    if (part) this.wound = part;
    if (this.state === 'limp' && this.ragdoll) {
      this.ragdoll.push(part ?? 'chest', impulse);
      this.limpFor = Math.max(this.limpFor, this.ragdoll.time + limp);
      if (out && !this.out) this.leave(tick, events);
      return;
    }
    const p = this.player;
    const tone = part === 'head' ? 0 : out ? 0.35 : 0.9;
    this.ragdoll = new RagdollBody(p.position, p.velocity, p.yaw, 0.1, clamp(p.stature, 0.5, 1), tone);
    this.ragdoll.push(part ?? 'chest', impulse);
    this.state = 'limp';
    this.limpFor = Math.max(LIMP_LEAST, limp);
    this.driver.follow([]);
    this.laser = null;
    this.diving = 0;
    this.act('limp', 99);
    events.push({ type: 'reaction', tick, unit: this.id, kind: 'fall', at: { ...p.position }, impulse, part });
    if (out) this.leave(tick, events);
  }
  private leave(tick: number, events: HuntEvent[]): void {
    this.out = true;
    this.intent = 'out';
    this.sees = false;
    events.push({ type: 'reaction', tick, unit: this.id, kind: 'down', at: { ...this.com }, impulse: v3(), part: this.wound });
  }

  /** Off balance but up: arms out, a few uncontrolled steps. */
  shake(dv: V3, seconds: number, part: BodyPart | null, tick: number, events: HuntEvent[]): void {
    if (this.state !== 'up' || this.inside) return;
    this.stagger = Math.max(this.stagger, seconds);
    this.impulse = { ...dv };
    this.player.shove(dv);
    this.act('stagger', seconds);
    this.aimT = 0;
    events.push({ type: 'reaction', tick, unit: this.id, kind: 'stagger', at: { ...this.player.position }, impulse: dv, part });
  }

  /** The body for one tick. `input` comes from the mind; null means whatever the driver says. */
  step(tick: number, input: InputFrame | null, events: HuntEvent[]): void {
    this.gestureT += DT;
    if (this.gestureT > this.gestureFor && this.gesture !== 'none') this.gesture = 'none';
    this.impulse = mad(v3(), this.impulse, 1 - 3 * DT);
    if (this.inside) {
      this.breath = Math.min(1, this.breath + DT / 40);
      return;
    }
    if (this.state === 'limp') {
      this.lie(tick, events);
      return;
    }
    if (this.state === 'rising') {
      this.riseT += DT;
      this.player.step({ ...NO_INPUT, yaw: this.player.yaw, crouch: this.riseT < RISE * 0.6 });
      this.pass(tick, events);
      if (this.riseT < RISE) return;
      this.state = 'up';
      this.ragdoll = null;
      return;
    }
    const p = this.player;
    let frame = input ?? this.driver.frame(p, this.speed());
    if (this.stagger > 0) {
      this.stagger -= DT;
      // Arms and feet are busy keeping the body up.
      const v = p.velocity;
      frame = { ...NO_INPUT, yaw: p.yaw, moveY: lenH(v) > 1 ? 0.4 : 0 };
    } else if (!input) this.watchTheWay(tick, events);
    p.step(frame);
    this.pass(tick, events);
    this.breathe(tick, events);
  }

  /** Pace that the lungs and the situation allow. */
  private speed(): number {
    const calm = this.intent === 'post' || this.intent === 'back';
    if (calm) return 1.4;
    if (this.intent === 'look' || this.intent === 'search') return Math.min(this.pace, 2.6);
    return this.pace * this.stride * lerp(0.62, 1, clamp01(this.breath * 2.2));
  }

  private breathe(tick: number, events: HuntEvent[]): void {
    const v = lenH(this.player.velocity);
    const climbing = this.player.mode !== 'ground' && this.player.mode !== 'air' ? 1 : 0;
    const limit = this.pace * 0.55;
    const long = this.kind === 'interceptor' ? 46 : 24;
    if (v > limit || climbing) this.breath -= (DT / long) * (((v - limit) / (this.pace * 0.45)) ** 1.3 || 0) + climbing * (DT / 14);
    else this.breath += DT / (v < 0.5 ? 13 : 34);
    this.breath = clamp01(this.breath);
    if (this.breath <= 0.04 && this.resting <= 0) {
      this.resting = this.rng.range(3, 6) * (this.voice === 'w1' ? 1.4 : 1);
      this.act('winded', this.resting);
      events.push({ type: 'reaction', tick, unit: this.id, kind: 'winded', at: { ...this.player.position }, impulse: v3(), part: null });
    }
    if (this.resting > 0) this.resting -= DT;
    if (tick % 30 === this.id % 30) this.player.condition = this.strength * lerp(0.78, 1, clamp01(this.breath * 1.6)) * (this.wound === 'leftLeg' || this.wound === 'rightLeg' ? 0.5 : 1);
  }

  /** Forwards what the body did, and lets hard falls count. */
  private pass(tick: number, events: HuntEvent[]): void {
    for (const e of this.player.drain()) {
      if (e.type === 'near-miss' || e.type === 'verb') continue;
      events.push({ type: 'unit-body', tick, unit: this.id, event: e });
      if (e.type === 'landing' && this.state === 'up' && (e.result === 'hard' || e.result === 'fatal')) {
        const bad = e.impact > 11.5;
        this.fall(v3(0, -e.impact * 6, 0), null, e.impact > 8.5 ? 6 : 1.6, bad, tick, events);
        if (!bad && e.impact > 8.5 && !this.out) {
          // An ankle: awake, and done for today.
          this.wound = 'leftLeg';
          this.leave(tick, events);
        }
        return;
      }
    }
  }

  /** Nobody gets up under somebody else's feet. */
  pin(): void {
    if (this.ragdoll) this.limpFor = Math.max(this.limpFor, this.ragdoll.time + 0.15);
  }

  private lie(tick: number, events: HuntEvent[]): void {
    const doll = this.ragdoll as RagdollBody;
    doll.step(this.world);
    if (doll.hit && doll.hit.speed > 11 && !this.out) {
      doll.tone = 0;
      this.leave(tick, events);
    }
    if (doll.pelvis.y < this.map.grid.bounds.min.y - 25) {
      doll.asleep = true;
      if (!this.out) this.leave(tick, events);
    }
    if (this.out || doll.time < this.limpFor || (!doll.asleep && len(doll.velocity) > 0.5)) return;
    // Up again, from where the body lies.
    const at = doll.pelvis;
    const ground = this.world.raycast({ ...at, y: at.y + 0.3 }, v3(0, -1, 0), 2);
    const cell = this.map.grid.near(ground ? ground.point : at, 1.2, 0.8, 1.2);
    if (cell < 0) {
      this.leave(tick, events);
      return;
    }
    const spot = this.map.grid.at(cell);
    const near = ground && distH(ground.point, spot) < 0.5 ? ground.point : spot;
    const f = sub(doll.point(2), doll.pelvis);
    this.player = this.body(near, yawOf(lenH(f) > 0.05 ? f : v3(0, 0, -1)));
    this.state = 'rising';
    this.riseT = 0;
    this.breath = Math.min(this.breath, 0.6);
    events.push({ type: 'reaction', tick, unit: this.id, kind: 'rise', at: { ...near }, impulse: v3(), part: null });
  }

  // Way ------------------------------------------------------------------------------------------------------------

  /** Looks at the next crossing before it is too late to stop, enters stairs, and notices when a way has failed. */
  private watchTheWay(tick: number, events: HuntEvent[]): void {
    const d = this.driver;
    if (d.state === 'lost') {
      const s = d.way[d.index];
      if (s?.cross) this.fear(s.cross.index, 14);
      d.follow([]);
      if (this.goal >= 0) this.wantsWay = true;
      return;
    }
    if (d.state === 'arrived') {
      if (this.goal >= 0 && !this.wantsWay) {
        if (this.whole) this.arrived = true;
        else this.wantsWay = true;
      }
      return;
    }
    const stage = d.stage?.cross ? d.stage : d.next?.cross ? d.next : null;
    const cross = stage?.cross;
    if (!cross) return;
    if (cross.kind === 'stair') {
      if (distH(this.player.position, cross.off) < 1.1 && this.player.mode === 'ground') this.enter(cross.index, tick);
      return;
    }
    if (this.judged === cross.index) return;
    if (distH(this.player.position, cross.off) > 5) return;
    this.judged = cross.index;
    const link = this.map.links[cross.index] as Link;
    const depth = cross.gap > 1.5 ? 1 : 0;
    const doubt = Math.max(0, cross.gap - 2.4) * 0.11 * depth + Math.max(0, -cross.rise - 2.4) * 0.12 + link.risk[this.mover] * 0.5 + (1 - this.breath) * 0.2 * depth + this.dread(cross.index) * 0.02;
    if (this.rng.next() < clamp(doubt - this.nerve * 0.22, 0, 0.85)) {
      this.fear(cross.index, 45);
      d.follow([]);
      // Long enough for somebody who looks back to see it.
      this.act('refuse', 1.5);
      this.busy = 1.3;
      this.refused = tick;
      if (this.goal >= 0) this.wantsWay = true;
      events.push({ type: 'reaction', tick, unit: this.id, kind: 'refuse', at: { ...cross.off }, impulse: v3(), part: null });
      return;
    }
    // Tired legs misjudge the edge.
    const clumsy = (1 - this.breath) * 0.3 + link.risk[this.mover] * 0.25 + (this.kind === 'warden' ? 0.12 : 0.04);
    d.slip = this.rng.next() < clumsy ? { late: this.rng.range(-0.3, 0.75), aim: this.rng.range(-0.09, 0.09) } : { late: this.rng.range(-0.08, 0.08), aim: 0 };
  }
  refused = -1e9;

  private enter(link: number, tick: number): void {
    const l = this.map.links[link] as Link;
    this.inside = { until: tick + Math.round((l.time[this.mover] * 120 * FITNESS[this.mover].pace) / this.pace), exit: l.to, since: tick };
    this.driver.follow([]);
    this.sees = false;
    this.share = 0;
  }

  /** Comes out of the door. */
  emerge(tick: number): void {
    const { exit } = this.inside as NonNullable<Unit['inside']>;
    this.inside = null;
    const at = this.map.grid.at(exit);
    const look = this.own ? yawOf(sub(this.own.at, at)) : this.rng.range(-3, 3);
    this.player = this.body(at, look);
    this.gaze = yawDir(look);
    this.driver.follow([]);
    this.arrived = this.goal === exit;
    if (this.goal >= 0 && !this.arrived) this.wantsWay = true;
    this.readyAt = tick;
  }

  /** Points the eyes: at what matters, or wandering along the way ahead. */
  look(tick: number): void {
    const p = this.player;
    let to: V3;
    if (this.lookAt) to = norm(sub(this.lookAt, p.eye), this.gaze);
    else {
      // People glance around, more so when they search.
      const wide = this.intent === 'search' || this.intent === 'look' || this.intent === 'cover' ? 1.25 : 0.55;
      const t = tick * DT;
      const swing = M.sin(t * 0.9 + this.id * 1.7) * 0.7 + M.sin(t * 0.37 + this.id) * 0.3;
      to = yawDir(p.yaw + swing * wide);
      to.y = -0.06;
    }
    const k = 1 - M.exp(-(tick - this.startled < 100 ? 18 : 7) * DT * 6);
    this.gaze = norm(mad(this.gaze, sub(to, this.gaze), k), this.gaze);
  }

  /** Distance to walk is what counts for hands, not height. */
  near(p: V3, r: number): boolean {
    return dist(this.player.position, p) < r;
  }

  snapshot(): UnitSnapshot {
    const doll = this.ragdoll;
    return {
      id: this.id,
      kind: this.kind,
      voice: this.voice,
      intent: this.intent,
      gesture: this.gesture,
      gestureTime: this.gestureFor > 0 && this.gesture !== 'none' ? clamp01(this.gestureT / this.gestureFor) : 0,
      body: this.player.snapshot(),
      gaze: mad(this.eye, this.gaze, 12),
      target: this.target && { ...this.target },
      weapon: this.weapon,
      alert: this.alert,
      sees: this.sees,
      breath: this.breath,
      impulse: { ...this.impulse },
      wound: this.wound,
      ragdoll: doll && {
        points: doll.shown.slice(),
        weight: this.state === 'rising' ? 1 - clamp01(this.riseT / RISE) : 1,
        tone: doll.tone,
        prone: doll.prone,
      },
      glint: this.glint,
      laser: this.laser && { from: { ...this.laser.from }, to: { ...this.laser.to }, lock: this.laser.lock },
    };
  }
}

export const feetOf = (com: V3): V3 => ({ ...com, y: com.y - BODY.stand });
