import * as M from '../../core/exact';
import type { Rng } from '../../core/rng';
import type { CollisionWorld } from '../collision';
import { DT } from '../contract';
import { surfaceProps } from '../surfaces';
import { G } from '../tuning';
import { clamp, clamp01, dist, distH, dot, len, lenH, lerp, mad, mul, norm, sub, v3, wrapAngle, yawDir, yawOf, type V3 } from '../vec';
import type { HuntEvent, KestrelSnapshot } from './contract';
import type { Track } from './senses';

const MASS = 6.4;
/** Hardest thrust above its own weight, m/s². Gusts at roof height can be stronger than this. */
const THRUST = 7;
const TOP = 11;
const CABLE = 6.5;
/** Newtons. A tug that spoils a stride, not a winch. */
const PULL = 140;

/**
 * The air over the roofs: a steady sea breeze that is squeezed and torn at edges and in gaps. The same function for
 * everybody, so a player who learns where it blows can use it.
 */
export function wind(p: V3, t: number, roof: number): V3 {
  const above = clamp01((p.y - roof + 1) / 9);
  const gust = 0.5 + 0.5 * M.sin(t * 0.31 + p.x * 0.021) * M.sin(t * 0.173 + p.z * 0.017 + 2);
  const speed = lerp(2.2, 6.5, above) * (0.6 + 0.9 * gust ** 2);
  const turn = 0.35 * M.sin(t * 0.77 + p.x * 0.05) + 0.25 * M.sin(t * 1.9 + p.z * 0.08);
  // From the south-west, off the sea.
  return { x: speed * (0.72 + turn * 0.5), y: 0.8 * M.sin(t * 1.3 + p.x * 0.07) * above, z: speed * (-0.62 + turn) };
}

/** A spotting drone with a tether. Flown by a bored man in a van who sees what its camera sees. */
export class Kestrel {
  intent: KestrelSnapshot['intent'] = 'arrive';
  velocity: V3 = v3();
  yaw = 0;
  private pitch = 0;
  private roll = 0;
  private throttle = 0.5;
  gaze: V3 = v3(0, -0.4, -1);
  sees = false;
  alert = 0;
  own: Track | null = null;
  seenTick = -1e9;
  tether: { end: V3; held: boolean; strain: number; charge: number } | null = null;
  /** Counts down from the call "closing for the tether" to the shot. */
  private windup = 0;
  private cooldown = 6;
  health = 1;
  private fooled = 0;
  private lost = 0;
  private spin = 0;
  private t: number;
  downAt = -1;
  goal: V3;

  constructor(
    readonly id: number,
    private readonly world: CollisionWorld,
    readonly rng: Rng,
    public position: V3,
    goal: V3,
  ) {
    this.goal = goal;
    this.t = rng.range(0, 60);
  }

  /** The director lets the runner breathe. */
  resting = false;

  get flying(): boolean {
    return this.intent !== 'fall' && this.intent !== 'wreck';
  }

  strike(impulse: V3, damage: number, tick: number, events: HuntEvent[]): void {
    if (!this.flying) return;
    this.velocity = mad(this.velocity, impulse, 1 / MASS);
    this.health -= damage;
    events.push({ type: 'kestrel', tick, kestrel: this.id, what: 'bump', at: { ...this.position } });
    if (this.health <= 0) this.down(tick, events);
    else this.intent = 'recover';
  }
  private down(tick: number, events: HuntEvent[]): void {
    this.intent = 'fall';
    this.tether = null;
    this.sees = false;
    this.downAt = tick;
    this.spin = this.rng.range(-9, 9);
    events.push({ type: 'kestrel', tick, kestrel: this.id, what: 'down', at: { ...this.position } });
  }

  /**
   * One tick. `mayTether` is the director's leave. Returns what its pilot would say.
   * `hook` tells whether the cable meets the runner, without telling where the runner is.
   */
  step(tick: number, track: Track | null, mayTether: boolean, roof: number, hook: (from: V3, dir: V3) => V3 | null, events: HuntEvent[]): 'track' | 'wind' | 'glass' | 'tether' | 'down' | null {
    this.t += DT;
    const p = this.position;
    if (!this.flying) {
      if (this.intent === 'fall') this.drop(tick);
      return null;
    }
    let say: ReturnType<Kestrel['step']> = null;
    const fresh = track !== null && tick - track.tick < 120 * 6;
    const seen = this.sees && this.own !== null;
    // Called off for a while: high and away, and its camera with it.
    const off = this.resting && !this.tether?.held && this.intent !== 'leave';
    if (off) {
      this.intent = 'search';
      this.sees = false;
      this.alert = this.windup = 0;
    } else if (this.intent !== 'leave') {
      if (seen && this.intent !== 'close' && this.intent !== 'recover') {
        if (this.intent !== 'track') say = 'track';
        this.intent = 'track';
        this.lost = 0;
      } else if (!seen && (this.intent === 'track' || this.intent === 'close')) {
        this.lost += DT;
        if (this.lost > 2.5) this.intent = 'search';
        this.windup = 0;
      }
      if (this.intent === 'arrive' && distH(p, this.goal) < 25) this.intent = 'search';
    }

    // Where to be: above and behind the shoulder of the mark, or circling where it was.
    let want = this.goal;
    const at = seen ? (this.own as Track).at : fresh ? (track as Track).at : null;
    if (this.intent === 'track' && at) want = { x: at.x - M.cos(this.t * 0.23) * 11, y: at.y + 6.5, z: at.z - M.sin(this.t * 0.23) * 11 };
    else if (this.intent === 'close' && at) want = { x: at.x - this.gaze.x * 4.5, y: at.y + 2.6, z: at.z - this.gaze.z * 4.5 };
    else if (off && at) want = { x: at.x + M.cos(this.t * 0.1) * 75, y: at.y + 34, z: at.z + M.sin(this.t * 0.1) * 75 };
    else if (this.intent === 'search' && at) want = { x: at.x + M.cos(this.t * 0.4) * 16, y: at.y + 11, z: at.z + M.sin(this.t * 0.4) * 16 };
    else if (this.intent === 'recover') want = { x: p.x, y: p.y + 4, z: p.z };

    // Glass shows a second runner. For a moment the machine follows that one.
    if (this.fooled > 0) {
      this.fooled -= DT;
      this.sees = false;
      want = mad(p, this.gaze, 5);
    } else if (seen && tick % 30 === this.id % 30) {
      const beyond = this.world.raycast(p, norm(sub((this.own as Track).at, p)), 45);
      if (beyond && surfaceProps(beyond.surface).class === 'glass' && this.rng.next() < 0.35) {
        this.fooled = this.rng.range(1.8, 3.2);
        this.alert = 0;
        this.sees = false;
        say = 'glass';
        events.push({ type: 'kestrel', tick, kestrel: this.id, what: 'glass', at: beyond.point });
      }
    }

    if (at) this.gaze = norm(mad(this.gaze, sub(norm(sub(at, p)), this.gaze), 1 - M.exp(-4 * DT)), this.gaze);
    else this.gaze = norm({ x: M.sin(this.t * 0.5), y: -0.7, z: M.cos(this.t * 0.5) });

    say = this.shootTether(tick, mayTether, at, hook, events) ?? say;
    const blown = this.fly(tick, want, roof, events);
    if (this.intent !== 'fall' && blown) say = 'wind';
    // `fly` may have broken it.
    return (this.intent as KestrelSnapshot['intent']) === 'fall' ? 'down' : say;
  }

  private shootTether(tick: number, may: boolean, at: V3 | null, hook: (from: V3, dir: V3) => V3 | null, events: HuntEvent[]): 'tether' | null {
    this.cooldown = Math.max(0, this.cooldown - DT);
    if (this.tether?.held) return null;
    if (this.tether) {
      // A miss is wound in again.
      this.tether.charge -= DT * 2;
      if (this.tether.charge <= 0) this.tether = null;
      return null;
    }
    if (this.windup > 0) {
      this.windup -= DT;
      if (this.windup > 0 || !at) return null;
      const dir = norm(sub(at, this.position));
      const hit = dist(at, this.position) < CABLE && this.world.clear(this.position, at) ? hook(this.position, dir) : null;
      this.tether = { end: hit ?? mad(this.position, dir, CABLE), held: hit !== null, strain: 0, charge: hit ? 0 : 1 };
      this.cooldown = this.rng.range(9, 14);
      this.intent = 'track';
      events.push({ type: 'kestrel', tick, kestrel: this.id, what: 'tether', at: { ...this.tether.end } });
      return null;
    }
    if (!may || !at || !this.sees || this.cooldown > 0) return null;
    if (this.intent === 'track' && distH(at, this.position) < 16) this.intent = 'close';
    if (this.intent === 'close' && dist(at, this.position) < CABLE * 0.95 && lenH(this.velocity) < 9) {
      this.windup = 1.5;
      return 'tether';
    }
    return null;
  }

  /**
   * Keeps the cable on a body. Returns the pull on the runner as a change of speed, or null when it tears.
   * The machine is light: whoever drops off an edge or turns a corner takes it along.
   */
  haul(tick: number, body: V3, velocity: V3, events: HuntEvent[]): V3 | null {
    const c = this.tether;
    if (!c?.held) return null;
    c.end = { ...body };
    const to = sub(this.position, body);
    const l = len(to);
    const dir = mul(to, 1 / Math.max(0.01, l));
    const stretch = l - CABLE * 0.72;
    if (!this.world.clear(this.position, body)) {
      this.release(tick, events, 'snag');
      this.strike(mul(dir, -22), 0.45, tick, events);
      return null;
    }
    c.charge += DT / 1.4;
    if (stretch <= 0) return v3();
    const force = Math.min(PULL, stretch * 90);
    c.strain = clamp01(c.strain + (force / PULL) * DT * 0.7 + Math.max(0, -dot(velocity, dir) - 3) * DT * 0.22);
    this.velocity = mad(this.velocity, dir, (-force / MASS) * DT * 0.55);
    if (c.strain >= 1 || l > CABLE * 1.5) {
      this.release(tick, events, 'snag');
      this.intent = 'recover';
      return null;
    }
    return mul(dir, (force / 72) * DT);
  }
  release(tick: number, events: HuntEvent[], what: 'snag' | null): void {
    this.tether = null;
    this.cooldown = this.rng.range(8, 13);
    if (what) events.push({ type: 'kestrel', tick, kestrel: this.id, what, at: { ...this.position } });
  }

  private fly(tick: number, want: V3, roof: number, events: HuntEvent[]): boolean {
    const p = this.position;
    const air = wind(p, tick * DT, roof);
    const to = sub(want, p);
    const far = len(to);
    const pace = Math.min(TOP, far * 1.1);
    let wish = mul(norm(to), pace);
    // Feels for walls along the way it moves and slides past them.
    if (tick % 4 === this.id % 4 && len(this.velocity) > 0.5) {
      const v = norm(this.velocity);
      const wall = this.world.raycast(p, v, 1.2 + len(this.velocity) * 0.7);
      this.shy = wall ? mad(mul(wall.face, 5), v3(0, 1, 0), 3.5) : mul(this.shy, 0.5);
    }
    wish = mad(wish, this.shy, 1);
    const slow = this.intent === 'recover' ? 0.5 : 1;
    let a = mul(sub(wish, this.velocity), 2.6 * slow);
    const push = len(a);
    if (push > THRUST) a = mul(a, THRUST / push);
    // Drag pulls towards the speed of the air, which is what a gust is.
    const drag = mul(sub(air, this.velocity), 0.5);
    this.velocity = mad(mad(this.velocity, a, DT), drag, DT);
    const move = mul(this.velocity, DT);
    const hit = this.world.sweep(p, p, 0.28, move);
    let blown = false;
    if (hit) {
      const into = -dot(this.velocity, hit.normal);
      this.position = mad(p, norm(move), Math.max(0, hit.dist - 0.002));
      this.velocity = mad(this.velocity, hit.normal, into * 1.4);
      if (into > 2) this.strike(v3(), into * 0.09, tick, events);
      if (into > 7) this.down(tick, events);
    } else this.position = mad(p, move, 1);
    if (lenH(air) > 8.2 && push > THRUST * 0.9 && tick % 240 === this.id) {
      blown = true;
      events.push({ type: 'kestrel', tick, kestrel: this.id, what: 'gust', at: { ...p } });
    }
    const right = yawDir(this.yaw - Math.PI / 2);
    this.yaw = wrapAngle(this.yaw + clamp(wrapAngle(yawOf(this.gaze) - this.yaw) * 4, -4, 4) * DT);
    const k = 1 - M.exp(-9 * DT);
    this.pitch += (clamp(-dot(a, yawDir(this.yaw)) / G, -0.6, 0.6) - this.pitch) * k;
    this.roll += (clamp(dot(a, right) / G, -0.6, 0.6) - this.roll) * k;
    this.throttle = clamp01(0.45 + a.y * 0.04 + push * 0.05);
    return blown;
  }
  private shy: V3 = v3();

  private drop(tick: number): void {
    this.velocity.y -= G * DT;
    this.throttle *= 0.97;
    this.roll += this.spin * DT;
    this.yaw += this.spin * 0.6 * DT;
    const move = mul(this.velocity, DT);
    const hit = this.world.sweep(this.position, this.position, 0.2, move);
    if (!hit && this.position.y > -30) {
      this.position = mad(this.position, move, 1);
      return;
    }
    this.velocity = v3();
    this.throttle = 0;
    this.intent = 'wreck';
    this.downAt = tick;
  }

  snapshot(): KestrelSnapshot {
    return {
      id: this.id,
      intent: this.intent,
      position: { ...this.position },
      velocity: { ...this.velocity },
      yaw: this.yaw,
      pitch: this.pitch,
      roll: this.roll,
      throttle: this.throttle,
      gaze: { ...this.gaze },
      sees: this.sees,
      tether: this.tether && { ...this.tether, end: { ...this.tether.end } },
    };
  }
}
