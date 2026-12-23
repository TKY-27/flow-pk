import { FITNESS } from '../nav/driver';
import type { Flood, NavMap } from '../nav/graph';
import { RUNNER } from '../nav/links';
import { clamp, distH, dot, lenH, mad, norm, v3, type V3 } from '../vec';
import type { Alarm, HuntEvent } from './contract';
import type { Rules } from './rules';
import type { Track } from './senses';
import type { Speech } from './speech';
import type { Order, Unit } from './unit';

/** Where a runner could be and is likely to be going, worked out from the last report and the map alone. */
export interface Forecast {
  /** Runner's travel time from the last report to every tile. */
  flood: Flood;
  made: number;
  basis: Track;
  heading: V3;
}

/** Names of places for the dispatcher: the keys of the `last_seen` pool. */
export type District = (p: V3) => string | null;

const compass = (h: V3): string => (Math.abs(h.x) > Math.abs(h.z) ? (h.x > 0 ? 'east' : 'west') : h.z > 0 ? 'south' : 'north');

/**
 * The radio and the dispatcher behind it. It knows only what units report, some seconds late, and turns that into
 * orders: who presses, who goes ahead, who holds a stair, who looks behind which chimney.
 */
export class Net {
  alarm: Alarm = 'quiet';
  track: Track | null = null;
  forecast: Forecast | null = null;
  /** When the net last heard of a sighting. */
  heardAt = -1e9;
  private readonly mail: { due: number; track: Track; from: Unit | null }[] = [];
  private trail: Track[] = [];
  heading: V3 | null = null;
  private spokenHeading = '';
  private spokenPlace = '';
  private readonly cleared = new Map<number, number>();
  private readonly floods = new Map<number, { tick: number; flood: Flood }>();
  private turn = 0;
  /** People who may press at once, and people who may run alongside. The director turns this down to let the runner breathe. */
  pressers = 2;
  flankers = 1;
  /** The runner has only one way on, and nowhere to go aside. Nobody waits on it: whoever comes, comes from behind. */
  behind = false;
  /** Everybody who is not already at arm's length stays back and gets into place. */
  hold = false;

  constructor(
    private readonly map: NavMap,
    private readonly rules: Rules,
    private readonly speech: Speech,
    private readonly events: () => HuntEvent[],
    private readonly district: District,
    /** Whether one place can be seen from another, by the shape of the city alone. */
    private readonly open: (a: V3, b: V3) => boolean,
  ) {}

  /** Somebody keys the radio. It takes a moment to say and a moment to sink in. */
  report(tick: number, track: Track, from: Unit | null): void {
    this.mail.push({ due: tick + Math.round(this.rules.radio * 120), track, from });
  }

  step(tick: number, units: readonly Unit[]): void {
    for (let i = 0; i < this.mail.length; i++) {
      const m = this.mail[i]!;
      if (m.due > tick) continue;
      this.mail.splice(i--, 1);
      if (!this.track || m.track.tick > this.track.tick) this.learn(tick, m.track, units);
    }
    if (tick % 30 === 0) this.mood(tick, units);
    if (this.alarm === 'quiet' || !this.track) return;
    // One piece of thinking per slot, so the cost is even.
    if (tick % 12 === 3) this.refreshFlood(tick, units);
    if (tick % 60 === 9) this.foresee(tick);
    if (tick % 120 === 21) this.assign(tick, units);
  }

  private learn(tick: number, track: Track, units: readonly Unit[]): void {
    this.track = track;
    if (track.shot) this.heardAt = tick;
    if (track.source !== 'sight') return;
    this.heardAt = tick;
    this.trail.push(track);
    this.trail = this.trail.filter((t) => track.tick - t.tick < 14 * 120);
    const old = this.trail[0]!;
    const gone = v3(track.at.x - old.at.x, 0, track.at.z - old.at.z);
    if (lenH(gone) > 9) {
      this.heading = norm(gone);
      const c = compass(this.heading);
      if (c !== this.spokenHeading && this.speech.say(tick, 'heading', 'net', [c], () => this.heading !== null && compass(this.heading) === c)) this.spokenHeading = c;
    }
    const place = this.district(track.at);
    if (place && place !== this.spokenPlace && units.some((u) => u.able) && this.speech.say(tick, 'last_seen', 'net', [place], () => this.track !== null && this.district(this.track.at) === place)) this.spokenPlace = place;
  }

  private set(tick: number, alarm: Alarm): void {
    if (alarm === this.alarm) return;
    this.events().push({ type: 'alarm', tick, alarm, from: this.alarm });
    this.alarm = alarm;
    const still = (): boolean => this.alarm === alarm;
    if (alarm === 'contact') this.speech.say(tick, 'net_state', 'net', ['contact'], still);
    if (alarm === 'search') this.speech.say(tick, 'net_state', 'net', ['lost'], still);
    if (alarm === 'widen') this.speech.say(tick, 'net_state', 'net', ['widen'], still);
  }

  private mood(tick: number, units: readonly Unit[]): void {
    const age = (tick - this.heardAt) / 120;
    const seen = units.some((u) => u.sees);
    if (this.heardAt < 0) return;
    if (seen && age < 6) this.set(tick, 'contact');
    // Losing sight for a moment is not losing the runner.
    else if (age < 3.5 && this.alarm === 'contact') return;
    else if (age < 9) this.set(tick, this.alarm === 'quiet' ? 'contact' : 'pursuit');
    else if (age < 9 + this.rules.patience) this.set(tick, 'search');
    else if (age < 120) this.set(tick, 'widen');
    else if (this.alarm !== 'quiet') {
      this.set(tick, 'quiet');
      this.speech.say(tick, 'net_state', 'net', ['standdown'], () => this.alarm === 'quiet');
      this.track = null;
      this.forecast = null;
      this.heading = null;
      this.trail = [];
      this.spokenHeading = this.spokenPlace = '';
      this.cleared.clear();
    }
  }

  /** The same thought a person has: they were there, going that way, so now they can be here or here. */
  private foresee(tick: number): void {
    const t = this.track as Track;
    if (this.forecast && this.forecast.basis === t) return;
    const lead = this.rules.predicts ? 0.6 : 0;
    const cell = this.map.locate(mad(t.at, t.velocity, lead));
    if (cell < 0) return;
    const now = lenH(t.velocity) > 2 ? norm(v3(t.velocity.x, 0, t.velocity.z)) : null;
    const heading = now && this.heading ? norm(v3(now.x + this.heading.x * 1.2, 0, now.z + this.heading.z * 1.2)) : (now ?? this.heading ?? v3());
    this.forecast = { flood: this.map.flood(cell, RUNNER, 24), made: tick, basis: t, heading };
  }

  private refreshFlood(tick: number, units: readonly Unit[]): void {
    const active = units.filter((u) => u.able && u.kind !== 'marksman');
    const u = active[this.turn++ % Math.max(1, active.length)];
    if (!u) return;
    const cell = this.map.locate(u.player.position);
    if (cell >= 0) this.floods.set(u.id, { tick, flood: this.map.flood(cell, u.mover, 32, u.dread) });
  }

  /** Seconds that a unit needs to a tile, by its last estimate. */
  private reach(u: Unit, tile: number): number {
    return (this.floods.get(u.id)?.flood.time[tile] ?? Infinity) * (FITNESS[u.mover].pace / u.pace);
  }

  /** Seconds that a unit needs to a place on its own feet. A guess for somebody who has just arrived. */
  time(u: Unit, p: V3): number {
    const cell = this.map.locate(p);
    if (!this.floods.has(u.id) || cell < 0) return distH(u.com, p) < 15 && Math.abs(u.com.y - p.y) < 1.5 ? 3 : 0;
    return this.reach(u, this.map.of[cell]!);
  }

  /** How much a tile lies on the way that the runner seems to be going, −1..1. */
  private along(f: Forecast, tile: number): number {
    const d = v3(this.map.centre[tile]!.x - f.basis.at.x, 0, this.map.centre[tile]!.z - f.basis.at.z);
    const l = lenH(d);
    return l < 1 || lenH(f.heading) < 0.1 ? 0 : dot(d, f.heading) / l;
  }

  clear(tile: number, tick: number): void {
    this.cleared.set(tile, tick);
    for (const n of this.map.beside[tile]!) this.cleared.set(n, tick);
  }
  private isClear(tile: number, tick: number): boolean {
    const at = this.cleared.get(tile);
    return at !== undefined && tick - at < 25 * 120;
  }

  private order(u: Unit, kind: Order['kind'], cell: number, tick: number, seconds: number): void {
    const same = u.order?.kind === kind && distH(this.map.grid.at(u.order.cell), this.map.grid.at(cell)) < 6;
    u.order = { kind, cell: same ? (u.order as Order).cell : cell, until: tick + seconds * 120, since: same ? (u.order as Order).since : tick };
  }

  private assign(tick: number, units: readonly Unit[]): void {
    const t = this.track as Track;
    const f = this.forecast;
    const hands = units.filter((u) => u.able && u.kind !== 'marksman' && u.resting <= 0 && !u.helping && (u.order?.kind !== 'perch'));
    if (hands.length === 0 || !f) return;
    const here = this.map.locate(t.at);
    if (here < 0) return;
    const tile = this.map.of[here]!;
    const since = (tick - t.tick) / 120;
    const near = [...hands].sort((a, b) => (b.sees ? 1 : 0) - (a.sees ? 1 : 0) || this.reach(a, tile) - this.reach(b, tile) || a.id - b.id);

    if (this.alarm === 'widen') {
      for (const u of near) if (!u.sees && u.order?.kind !== 'post') u.order = { kind: 'post', cell: u.home, until: tick + 60 * 120, since: tick };
      return;
    }
    if (this.alarm === 'search') {
      this.search(tick, near, f, here, since);
      return;
    }
    let press = 0;
    let cut = 0;
    let beside = 0;
    // Somebody has hands on the runner and says so. Whoever is near goes to help.
    const held = units.some((u) => u.intent === 'grapple');
    const taken: V3[] = [];
    // Where the runner is by now, going on as last seen.
    const now = mad(t.at, t.velocity, Math.min(since, 1.5));
    for (const u of near) {
      const mine = this.reach(u, tile);
      const warden = u.kind === 'warden';
      // Somebody on the way to a place stays on the way to it while it still makes sense. Half of cutting off is not dithering.
      const o = u.order;
      if (this.behind) {
        const after = (u.com.x - now.x) * f.heading.x + (u.com.z - now.z) * f.heading.z < 2;
        if (after && mine < 25 && press < this.pressers) {
          this.order(u, 'press', here, tick, 3);
          press++;
        } else u.order = null;
        continue;
      }
      if (o && (o.kind === 'cut' || o.kind === 'cover') && !u.sees && tick - o.since < 14 * 120) {
        const k = this.map.of[o.cell]!;
        const theirs = f.flood.time[k]! - since;
        if (theirs > 1 && theirs < 22 && this.along(f, k) > -0.2 && (o.kind === 'cover' || cut < this.rules.cutters)) {
          o.until = tick + 4 * 120;
          taken.push(this.map.grid.at(o.cell));
          if (o.kind === 'cut') cut++;
          continue;
        }
      }
      if (o?.kind === 'watch' && tick - o.since < 9 * 120) {
        const at = this.map.grid.at(o.cell);
        const d = distH(at, now);
        if (d > 7 && d < 55) {
          o.until = tick + 4 * 120;
          taken.push(at);
          continue;
        }
      }
      // Told to let go: out of sight, and ahead if that can be done.
      if (held && mine < 5 && !this.hold) {
        this.order(u, 'press', here, tick, 3);
        press++;
        continue;
      }
      if (this.hold) {
        // A place where the runner can still be seen is no hiding place.
        const keep = o?.kind === 'hide' && distH(this.map.grid.at(o.cell), now) > 11 && !(u.sees && tick - o.since > 2 * 120);
        const cell = keep ? o.cell : this.hide(u, f, now, taken);
        // Nowhere to go means staying where one is.
        this.order(u, 'hide', cell >= 0 ? cell : Math.max(0, this.map.locate(u.com)), tick, 6);
        taken.push(this.map.grid.at((u.order as Order).cell));
        continue;
      }
      // While pressure builds, runners go alongside before anybody goes straight in.
      if (!this.hold && !warden && beside < this.flankers && mine > 1.5) {
        const cell = this.beside(u, f, now, taken);
        if (cell >= 0) {
          this.order(u, 'flank', cell, tick, 3);
          taken.push(this.map.grid.at(cell));
          beside++;
          continue;
        }
      }
      // Somebody on the runner's heels stays there; the next one thinks about getting ahead.
      if (press < this.pressers && (this.hold ? u.sees && mine < 2.5 : mine < (warden ? (u.afoot ? 18 : 10) : 22))) {
        this.order(u, 'press', here, tick, 3);
        press++;
        continue;
      }
      if (this.rules.predicts && cut < this.rules.cutters && (press > 0 || this.hold)) {
        const cell = this.intercept(u, f, since, taken);
        if (cell >= 0) {
          this.order(u, 'cut', cell, tick, 4);
          taken.push(this.map.grid.at(cell));
          cut++;
          continue;
        }
      }
      const door = this.exit(u, f, taken);
      if (door >= 0) {
        this.order(u, 'cover', door, tick, 6);
        taken.push(this.map.grid.at(door));
        continue;
      }
      const spot = this.watch(u, f, now, taken);
      if (spot >= 0) {
        this.order(u, 'watch', spot, tick, 6);
        taken.push(this.map.grid.at(spot));
        continue;
      }
      if (u.order && u.order.until >= tick) continue;
      // Nothing to do here. Nobody walks home in the middle of a hunt: follow at a distance, or stay and listen.
      if (!this.hold && !warden && mine < 40) this.order(u, 'press', here, tick, 3);
      else {
        const cell = this.map.locate(u.com);
        if (cell >= 0) u.home = cell;
        u.order = null;
      }
    }
  }

  /** The best of many tiles by a cheap value, tried against a dear test in that order. −1 when none passes. */
  private pick(tiles: readonly number[], value: (k: number) => number, test: (k: number) => boolean, tries = 6): number {
    const good: { k: number; v: number }[] = [];
    for (const k of tiles) {
      const v = value(k);
      if (v > 0) good.push({ k, v });
    }
    good.sort((a, b) => b.v - a.v || a.k - b.k);
    for (const { k } of good.slice(0, tries)) if (test(k)) return this.map.rep[k]!;
    return -1;
  }

  /** A place across a lane, a little ahead and in the open, to which this unit can run while the runner runs here. */
  private beside(u: Unit, f: Forecast, now: V3, taken: readonly V3[]): number {
    const mine = this.floods.get(u.id)?.flood;
    const h = f.heading;
    if (!mine || lenH(h) < 0.1) return -1;
    return this.pick(mine.order, (k) => {
      const c = this.map.centre[k]!;
      const x = c.x - now.x;
      const z = c.z - now.z;
      const ahead = x * h.x + z * h.z;
      const side = Math.abs(x * h.z - z * h.x);
      const rise = c.y - now.y;
      if (ahead < 3 || ahead > 42 || side < 7 || side > 30 || rise < -5 || rise > 9 || this.map.size[k]! < 12) return 0;
      const spare = ahead / 4.5 - this.reach(u, k);
      if (spare < -3 || taken.some((p) => distH(p, c) < 9)) return 0;
      return 1.5 - Math.abs(ahead - 16) * 0.025 - Math.abs(side - 14) * 0.03 + Math.min(1.5, spare) * 0.15 + (rise > -1.5 ? 0.25 : 0);
    }, (k) => this.open({ ...this.map.centre[k]!, y: this.map.centre[k]!.y + 1.5 }, mad({ ...now, y: now.y + 0.5 }, h, 6)));
  }

  /** A place near by that the runner cannot look into from where they are or will be next, rather in front of them than behind. */
  private hide(u: Unit, f: Forecast, now: V3, taken: readonly V3[]): number {
    const mine = this.floods.get(u.id)?.flood;
    if (!mine) return -1;
    const eye = { ...now, y: now.y + 0.6 };
    // Not only from here: they are going to run on.
    const next = [mad(eye, f.heading, 14), mad(eye, f.heading, 30)];
    const head = (k: number): V3 => ({ ...this.map.centre[k]!, y: this.map.centre[k]!.y + 1.5 });
    const out = this.pick(mine.order, (k) => {
      const c = this.map.centre[k]!;
      const d = distH(c, now);
      const time = this.reach(u, k);
      if (d < 13 || d > 55 || time > 11 || this.map.size[k]! < 6 || taken.some((p) => distH(p, c) < 5)) return 0;
      return 2 - time * 0.09 - Math.abs(this.along(f, k)) * 0.4;
    }, (k) => !this.open(head(k), eye) && next.every((p) => !this.open(head(k), p)), 20);
    if (out >= 0) return out;
    // An open roof has no corner to go behind. Then away, and lower if there is a lower place.
    return this.pick(mine.order, (k) => {
      const c = this.map.centre[k]!;
      const d = distH(c, now);
      return d < 20 || this.reach(u, k) > 9 ? 0 : 1 + d * 0.02 - this.along(f, k) + Math.max(0, now.y - c.y) * 0.1;
    }, () => true);
  }

  /** A place from which somebody who cannot follow sees the way that the runner is going to take. */
  private watch(u: Unit, f: Forecast, now: V3, taken: readonly V3[]): number {
    const mine = this.floods.get(u.id)?.flood;
    if (!mine) return -1;
    const h = f.heading;
    const eye = { ...now, y: now.y + 0.5 };
    // Whoever is ahead already waits further ahead, so that the runner has to look at them for a while.
    const ahead = clamp(((u.com.x - now.x) * h.x + (u.com.z - now.z) * h.z) * 0.7, 16, 42);
    const next = mad(eye, h, ahead);
    const value = (k: number): number => {
      const c = this.map.centre[k]!;
      const d = distH(c, next);
      const time = this.reach(u, k);
      if (d > 45 || distH(c, now) < 9 || time > 14 || this.map.size[k]! < 12 || taken.some((p) => distH(p, c) < 12)) return 0;
      return 2 - time * 0.06 - Math.abs(d - 10) * 0.025 + clamp((c.y - now.y) * 0.1, -0.5, 0.5);
    };
    const head = (k: number): V3 => ({ ...this.map.centre[k]!, y: this.map.centre[k]!.y + 1.5 });
    const seen = this.pick(mine.order, value, (k) => this.open(head(k), eye));
    if (seen >= 0) return seen;
    const later = this.pick(mine.order, value, (k) => this.open(head(k), next));
    // No view from anywhere: at least nearer to where it is going to happen.
    return later >= 0 ? later : this.pick(mine.order, value, () => true);
  }

  /** A place on the runner's likely way that this unit reaches first. −1 when there is none. */
  private intercept(u: Unit, f: Forecast, since: number, taken: readonly V3[]): number {
    let best = -1;
    let value = 0.25;
    for (const k of f.flood.order) {
      const theirs = f.flood.time[k]! - since;
      if (theirs < (this.hold ? 8 : 3.5) || theirs > 19) continue;
      const mine = this.reach(u, k);
      if (mine > theirs - 1.2) continue;
      const along = this.along(f, k);
      const v = along - Math.abs(theirs - 8) * 0.03 + Math.min(3, theirs - mine) * 0.05 + Math.min(1, this.map.size[k]! / 120) * 0.2;
      if (v <= value || taken.some((p) => distH(p, this.map.centre[k]!) < 14)) continue;
      value = v;
      best = k;
    }
    return best < 0 ? -1 : this.map.rep[best]!;
  }

  /** A way off the roofs that somebody should stand on: a stair door or a bridge near the likely way. */
  private exit(u: Unit, f: Forecast, taken: readonly V3[]): number {
    let best = -1;
    let value = -Infinity;
    for (const k of f.flood.order) {
      const theirs = f.flood.time[k]!;
      if (theirs < 4 || theirs > 22) continue;
      const doors = this.map.out[k]!.filter((i) => this.map.links[i]!.kind === 'stair');
      if (doors.length === 0) continue;
      const mine = this.reach(u, k);
      if (mine > 30) continue;
      const v = this.along(f, k) * 2 - mine * 0.05;
      if (v <= value || taken.some((p) => distH(p, this.map.centre[k]!) < 18)) continue;
      value = v;
      best = this.map.links[doors[0]!]!.from;
    }
    return best;
  }

  /** The trail is cold: one goes where the runner was last, the rest take the ways out, then the places not yet seen. */
  private search(tick: number, near: readonly Unit[], f: Forecast, here: number, since: number): void {
    const taken: V3[] = [];
    const hidden = lenH(f.basis.velocity) < 2.5;
    near.forEach((u, i) => {
      if (u.order?.kind === 'search' && u.order.until > tick && !u.arrived) {
        taken.push(this.map.grid.at(u.order.cell));
        return;
      }
      if (i === 0 && !this.isClear(this.map.of[here]!, tick)) {
        this.order(u, 'search', here, tick, 14);
        return;
      }
      if (this.rules.flushes && hidden && since < 22 && i <= 2) {
        const way = this.exit(u, f, taken);
        if (way >= 0) {
          this.order(u, 'cover', way, tick, 8);
          taken.push(this.map.grid.at(way));
          return;
        }
      }
      let best = -1;
      let value = -Infinity;
      for (const k of f.flood.order) {
        const theirs = f.flood.time[k]!;
        if (theirs > since + 3 || this.map.size[k]! < 24 || this.isClear(k, tick)) continue;
        const mine = this.reach(u, k);
        if (mine > 28) continue;
        const v = this.along(f, k) * 1.2 + clamp(theirs / (since + 1), 0, 1) - mine * 0.06;
        if (v <= value || taken.some((p) => distH(p, this.map.centre[k]!) < 11)) continue;
        value = v;
        best = k;
      }
      if (best >= 0) {
        this.order(u, 'search', this.map.rep[best]!, tick, 14);
        taken.push(this.map.centre[best]!);
      } else if (u.order && u.order.until < tick) u.order = null;
    });
  }

  forget(u: Unit): void {
    this.floods.delete(u.id);
  }
}
