import * as M from '../../core/exact';
import { INTERCEPTOR, RUNNER, WARDEN } from '../nav/links';
import { clamp, clamp01, dist, distH, dot, lenH, mad, norm, sub, v3, wrapAngle, yawOf, type V3 } from '../vec';
import type { HumanKind, UnitKind } from './contract';
import type { Hunt } from './hunt';
import type { Unit } from './unit';

const secs = (s: number): number => Math.round(s * 120);
/** Bodies that the picture keeps ready, by kind: `POOL` in src/game/view/people.ts. */
const CROWD: Readonly<Record<HumanKind, number>> = { warden: 9, interceptor: 7, marksman: 2 };

interface Arrival {
  due: number;
  kind: UnitKind;
  how: 'stair' | 'van' | 'launch';
  cell: number;
  /** The door they come through and when, if they walk from it to `cell` before they join in. */
  door: { at: V3; tick: number } | null;
  foam: number;
  tries: number;
}

/**
 * Sets the pace. It may see everything, because it decides who exists and when, never what anybody knows. People come
 * out of doors and vehicles that the runner cannot see at that moment, after the radio has announced them.
 */
export class Director {
  phase: 'rest' | 'build' | 'peak' = 'rest';
  /** 0 calm .. 1 as much as anybody can take. */
  stress = 0;
  private phaseT = 0;
  /** Waves that have ended. */
  private waves = 0;
  private restFor = 0;
  private readonly arrivals: Arrival[] = [];
  private nextAt = 0;
  private closeAt = 0;
  /** The runner is out in the open and has been seen there. */
  private open = false;
  private started = false;
  private escalated = new Set<UnitKind | 'foam'>();
  /** For the plausibility report: distance of every arrival, and whether the runner could see it. */
  readonly record: { tick: number; kind: UnitKind; how: string; distance: number; seen: boolean }[] = [];
  private turnAt = 0;
  /** Seconds of running left to the last roof, by a good runner's pace. */
  private away = Infinity;

  constructor(private readonly h: Hunt) {
    this.restFor = 5;
  }

  add(amount: number): void {
    this.stress = clamp01(this.stress + amount);
  }

  step(): void {
    const { h } = this;
    if (h.rules.alone) {
      if (h.tick % 12 === 5) this.story();
      return;
    }
    if (!this.started) {
      this.started = true;
      this.populate();
    }
    if (h.tick % 12 !== 5) return;
    const dt = 0.1;
    this.phaseT += dt;
    // What presses on somebody who runs: eyes, steps behind, a dot on the chest, hands, wounds.
    const seers = h.units.filter((u) => u.able && u.sees);
    // Those who have been told to hold back do not press, however near they stand.
    const close = seers.filter((u) => u.intent !== 'post' && u.order?.kind !== 'hide' && dist(u.com, h.player.position) < 18).length;
    const aimed = h.units.some((u) => u.laser !== null || (u.intent === 'shoot' && u.sees));
    const eyes = seers.length + h.kestrels.filter((k) => k.sees).length;
    const rise = Math.min(3, close) * 0.05 + (aimed ? 0.03 : 0) + (h.holds.length > 0 ? 0.15 : 0) + (h.runnerHealth.value < 0.4 ? 0.03 : 0);
    // Being watched from three roofs away is not pressure. It only keeps the heart from slowing down.
    this.stress = clamp01(this.stress + dt * (rise - (close > 0 ? 0.01 : eyes > 0 ? 0.025 : 0.045)));
    // Out in the open there is no rest. That is a thing of roofs, lanes and yards.
    this.open = (h.ground === 'street' && h.exposed > h.rules.callout) || (h.ground === 'deck' && h.exposed > 2);
    this.breathe();
    this.story();
    this.recycle();
    if (h.tick % 240 === 5) this.garrison();
    if (h.tick >= this.nextAt) this.call();
    if (h.tick >= this.closeAt && !h.outcome) {
      this.closeAt = h.tick + secs(h.rules.director.cadence[0] * h.rng.range(0.3, 0.6));
      if (h.ground === 'mole') this.closeIn(true);
      else if (this.open && h.ground === 'street') {
        this.closeIn(false);
        // One person in the way is stepped round. Two are a line.
        if (h.exposed > 15) this.closeIn(false);
      }
      else if (this.open && h.exposed > 6 && this.count('kestrel') === 0 && h.tick >= h.kestrelReady && h.rules.kestrels[2] > 0) this.order('kestrel', 0);
    }
    if (h.tick % 120 === 65) this.overlook();
    this.receive();
  }

  /** Pressure rises, peaks and lets go. Without the letting go there is no rising. */
  private breathe(): void {
    const { h } = this;
    const d = h.rules.director;
    const weak = h.runnerHealth.value < 0.35 && !d.merciless;
    // The first wave shows who they are. The later ones mean it.
    const long = this.waves === 0 ? 0.6 : 1;
    const turn = (phase: Director['phase']): void => {
      this.phase = phase;
      this.phaseT = 0;
      if (phase !== 'rest') return;
      this.waves++;
      // Whoever has not come yet is told to turn round.
      this.arrivals.length = Math.min(this.arrivals.length, 1);
      this.restFor = h.rng.range(d.rest[0], d.rest[1]) * (h.act === 3 ? 0.8 : 1);
      // A new wave has to earn its peak again.
      this.stress = Math.min(this.stress, 0.35);
      // Half a minute at a sprint is what lungs have. Whoever looks back sees them bent over their knees.
      for (const u of h.units) if (u.able && u.intent !== 'post' && u.intent !== 'grapple' && dist(u.com, h.player.position) < 22) u.breath = Math.min(u.breath, h.rng.range(0, 0.12));
    };
    if (this.open || h.ground === 'mole') {
      if (this.phase === 'rest') turn('build');
      else if (this.phase === 'build' && h.exposed > h.rules.callout + 4) turn('peak');
    } else if (this.phase === 'rest' && this.phaseT > this.restFor && !weak) turn('build');
    // Shaken off is shaken off: a wave ends when they have lost the runner, not when its time is up.
    else if (this.phase !== 'rest' && h.unseenFor > 5 && h.net.heardAt >= 0 && this.phaseT > 6 && !h.units.some((u) => u.able && dist(u.com, h.player.position) < 22)) turn('rest');
    else if (this.phase === 'build' && (this.stress > 0.55 || (this.phaseT > 20 * long && h.net.alarm === 'contact'))) turn('peak');
    else if (this.phase === 'build' && this.phaseT > 60) turn('rest');
    else if (this.phase === 'peak' && h.holds.length === 0 && (this.phaseT > d.peak * long || weak || (this.stress < 0.15 && this.phaseT > 12))) turn('rest');
    // First they run along, then they close in, then they let go and get into place for the next time.
    h.net.hold = this.phase === 'rest' && h.net.heardAt >= 0;
    // A stair, a ladder, a mole: with one way on, people who wait at its end are a wall and not a chase.
    const ahead = this.way().filter((x) => x.t > 1 && x.t < 11);
    const tight = ahead.length > 3 && ahead.filter((x) => h.map.size[x.k]! < 45).length > ahead.length * 0.6;
    h.net.behind = h.ground === 'mole' || tight;
    h.net.pressers = h.net.behind ? (tight ? 1 : 2) : this.open && h.ground === 'street' ? h.rules.street : this.phase === 'peak' && h.rules.director.merciless ? 2 : 1;
    // Running alongside is for roofs. In a street whoever comes, comes for the runner.
    h.net.flankers = this.open && h.ground === 'street' ? 0 : this.phase === 'peak' ? 1 : h.rules.flankers;
  }

  /** Whether somebody may use this right now. */
  allows(what: 'gun' | 'foam' | 'tether'): boolean {
    // Nobody fires along the mole: there is nothing to go behind.
    if (this.phase === 'rest' || this.h.ground === 'mole') return false;
    if (what === 'gun' && this.h.ground === 'deck') return this.h.exposed > 3;
    // Hands first. Guns come out when hands have not been enough.
    if (what === 'gun') return this.phase === 'peak';
    if (what === 'tether') return this.phase === 'peak' || this.h.rules.director.combine;
    return true;
  }

  // The story --------------------------------------------------------------------------------------------------------

  private story(): void {
    const { h } = this;
    const p = h.player.position;
    const [first, second] = [h.sites[0]!, h.sites[h.sites.length - 1]!];
    const heli = h.helicopter;
    const say = (beat: Parameters<Hunt['beat']>[0]): void => h.beat(beat);
    if (h.act === 1 && distH(p, first.at) < h.legLength * 0.62) {
      h.act = 2;
      say('act');
    }
    if (h.act < 3 && heli.state === 'inbound' && distH(p, first.at) < Math.min(135, h.legLength * 0.45)) {
      // Not in the middle of a fight, unless the fight does not end.
      this.turnAt ||= h.tick;
      if (h.holds.length === 0 && (this.stress < 0.5 || h.tick - this.turnAt > secs(12))) {
        heli.state = 'waved-off';
        this.turnAt = h.tick;
        say('turn');
        if (!h.rules.alone) this.order('marksman', 0, true);
      }
    }
    // The marker moves when the handler says where: "The pilot station."
    if (heli.state === 'waved-off' && h.tick - this.turnAt > secs(10.3)) {
      heli.state = 'holding';
      heli.site = second.id;
      heli.remaining = h.rules.fuel;
      h.goal = { site: second.id, position: { ...second.at } };
      h.act = 3;
      h.legLength = distH(p, second.at);
      // The last act comes soon, but a rest that is due is still taken.
      if (this.phase === 'rest') this.restFor = Math.min(this.restFor, this.phaseT + 12);
      say('turn-done');
    }
    if (h.act !== 3) return;
    const left = distH(p, second.at);
    if (!h.rules.alone && (heli.state === 'holding' || heli.state === 'waiting')) heli.remaining = Math.max(0, heli.remaining - 0.1);
    if (left < 95 && !h.onMole) {
      h.onMole = true;
      say('mole');
    }
    // The pilot comes down when the runner is about a minute away, as the roofs go and not as the bird flies.
    if (heli.state === 'holding' && left < 160 && h.tick % 240 < 12) {
      const cell = h.map.grid.near(second.at, 3, 2, 2);
      this.away = h.map.eta(h.map.locate(p), cell, RUNNER);
    }
    // On a short course he first has to come round from where he broke off.
    if (heli.state === 'holding' && (this.away < 45 || left < 45) && h.tick - this.turnAt > secs(26)) {
      heli.state = 'landing';
      this.turnAt = h.tick;
      say('helicopter-landing');
    } else if (heli.state === 'landing' && h.tick - this.turnAt > secs(8)) {
      heli.state = 'waiting';
      heli.remaining = 90;
    } else if (heli.remaining <= 0 && (heli.state === 'waiting' || heli.state === 'holding')) {
      heli.state = 'gone';
      say('helicopter-gone');
      h.finish('too_late');
    }
    if (heli.state === 'waiting' && dist(p, { ...second.at, y: second.at.y + 1 }) < 3.6) {
      say('boarding');
      h.finish('extracted');
    }
  }

  // People -----------------------------------------------------------------------------------------------------------

  /** Ordinary wardens on an ordinary day, at doors and stairs along the way, out of sight of the start. */
  private populate(): void {
    const { h } = this;
    const from = h.player.position;
    const to = h.goal.position;
    const doors = [...h.doors].sort((a, b) => distH(h.map.grid.at(a), from) - distH(h.map.grid.at(b), from) || a - b);
    const wanted = Math.max(3, h.rules.strength[0] - 2);
    let made = 0;
    const taken: V3[] = [];
    const lookout = this.lookout();
    if (lookout >= 0) {
      const at = h.map.grid.at(lookout);
      const u = h.join('warden', lookout, 'post', 0, M.atan2(at.x - from.x, at.z - from.z) + h.rng.range(-0.9, 0.9));
      taken.push(at);
      this.note(u.kind, 'post', at);
      made++;
    }
    for (let i = 0; i < doors.length * 2 && made < wanted; i++) {
      const cell = h.rng.pick(doors);
      const at = h.map.grid.at(cell);
      const d = distH(at, from);
      const along = dot(norm(v3(at.x - from.x, 0, at.z - from.z)), norm(v3(to.x - from.x, 0, to.z - from.z)));
      if (d < 45 || d > 190 || along < 0.3 || taken.some((p) => distH(p, at) < 25) || h.shown(at)) continue;
      taken.push(at);
      h.join('warden', cell, 'post', 0);
      this.note('warden', 'post', at);
      made++;
    }
  }

  /** The tiles of the way that a runner who knows the city would take from here, with the seconds to each. */
  private way(): { k: number; t: number }[] {
    const { h } = this;
    const { map } = h;
    if (h.tick - this.wayAt < 90) return this.wayNow;
    this.wayAt = h.tick;
    this.wayNow = [];
    const from = map.locate(mad(h.player.position, h.player.velocity, 0.6));
    const to = map.grid.near(h.goal.position, 3, 2, 2);
    if (from < 0 || to < 0) return this.wayNow;
    const route = map.route(from, to, RUNNER, undefined, (tile) => (map.centre[tile]!.y < h.streetY(map.centre[tile]!) + 2.5 ? 3.5 : 1));
    const { time } = map.flood(from, RUNNER, 30);
    this.wayNow = (route ?? []).map((x) => ({ k: x.cluster, t: time[x.cluster]! })).filter((x) => Number.isFinite(x.t));
    if (this.wayNow.length > 0) return this.wayNow;
    // The map knows no way to the goal. A person will try anyway, more or less straight at it.
    const at = map.grid.at(from);
    for (const t of [3, 7, 11, 16, 22, 28]) {
      const on = mad(at, norm(v3(h.goal.position.x - at.x, 0, h.goal.position.z - at.z)), t * 4.5);
      let best = -1;
      let near = 18;
      for (let k = 0; k < map.count; k++) {
        const c = map.centre[k]!;
        const d = distH(c, on) + Math.abs(c.y - at.y) * 0.7;
        if (d < near && map.size[k]! > 12) [near, best] = [d, k];
      }
      if (best >= 0) this.wayNow.push({ k: best, t });
    }
    return this.wayNow;
  }
  private wayAt = -1e9;
  private wayNow: { k: number; t: number }[] = [];

  /** Roofs and floors around a tile of the way, `near` to `far` metres from it, best first by how well a figure would read there. */
  private around(k: number, out: { k: number; v: number; from: V3; on: number }[], on: number, near: number, far: number): void {
    const { h } = this;
    const { map } = h;
    const from = map.centre[k]!;
    for (let i = 0; i < map.count; i++) {
      const c = map.centre[i]!;
      if (Math.abs(c.x - from.x) > far || Math.abs(c.z - from.z) > far || map.size[i]! < 12) continue;
      const d = distH(c, from);
      const rise = c.y - from.y;
      if (d < near || d > far || rise < -5 || rise > 8 || (h.low(c) && !h.low(from)) || h.district(c) === 'mole') continue;
      out.push({ k: i, on, from, v: 1 - Math.abs(d - 20) * 0.03 + (rise > -1 ? 0.25 : 0) + 0.3 * this.aheadOf(c) + h.rng.next() * 0.5 });
    }
  }

  /**
   * People who have been at their posts all day, along the way that is still ahead. They are put there while the place is
   * out of sight and far off, never closer than somebody could have been noticed, and know only what the radio tells them.
   */
  private garrison(): void {
    const { h } = this;
    if (h.outcome || this.full()) return;
    const p = h.player.position;
    const act = (h.act - 1) as 0 | 1 | 2;
    const way = this.way();
    // Only those count whom the runner is going to meet in the next half minute.
    const next = way.filter((x) => x.t > 3 && x.t < 28).map((x) => h.map.centre[x.k]!);
    const ahead = h.units.filter((u) => !u.out && u.kind !== 'marksman' && next.some((c) => distH(c, u.com) < 38));
    const runners = ahead.filter((u) => u.kind === 'interceptor').length;
    const wanted = Math.round(Math.min(h.rules.strength[act], h.rules.roof) * 0.5);
    if (ahead.length >= wanted) return;
    const kind = runners < Math.ceil(h.rules.interceptors[act] * 0.6) ? 'interceptor' : 'warden';
    const { map } = h;
    const good: { k: number; v: number; from: V3; on: number }[] = [];
    // Quiet means that nobody stands on the piece of the way that belongs to it.
    const quiet = this.phase === 'rest' && h.net.heardAt >= 0 ? this.restFor - this.phaseT + 3 : 0;
    for (const t of [11, 16, 22, 27]) {
      if (t < quiet) continue;
      const on = way.find((x) => x.t >= t);
      const from = way.find((x) => x.t >= t - 4);
      if (!on || !from) continue;
      this.around(from.k, good, on.k, 12, 40);
    }
    good.sort((a, b) => b.v - a.v || a.k - b.k);
    let best = -1;
    let tried = 0;
    for (const g of good) {
      const at = map.grid.at(map.rep[g.k]!);
      if (distH(at, p) < 35 || h.units.some((u) => distH(u.com, at) < 16)) continue;
      if (++tried > 24) break;
      // Out of sight now, and in the picture when the runner gets there.
      if (h.shown(at) || !h.world.clear({ ...g.from, y: g.from.y + 1.6 }, { ...at, y: at.y + 1.4 })) continue;
      if (kind === 'interceptor' && map.eta(map.rep[g.k]!, map.rep[g.on]!, INTERCEPTOR) > 9) continue;
      best = map.rep[g.k]!;
      break;
    }
    if (best < 0) return;
    h.join(kind, best, 'post', 0);
    this.note(kind, 'post', map.grid.at(best));
  }

  /** A roof ahead on which one of them stands against the sky, in view from the first step and too far away to do anything. */
  private lookout(): number {
    const { h } = this;
    const eye = h.player.eye;
    const { map } = h;
    let best = -1;
    let value = 0;
    for (let k = 0; k < map.count; k++) {
      const c = map.centre[k]!;
      const d = distH(c, eye);
      if (d < 24 || d > 70 || map.size[k]! < 12 || !map.grid.sky[map.rep[k]!] || Math.abs(c.y - eye.y) > 12) continue;
      const ahead = this.aheadOf(c);
      if (ahead < 0.5) continue;
      const head = { ...map.grid.at(map.rep[k]!) };
      head.y += 1.6;
      const v = 1 + ahead - Math.abs(d - 36) * 0.02 + h.rng.next() * 0.4;
      if (v + 2 <= value || !h.world.clear(eye, head) || !h.world.clear(eye, { ...head, y: head.y - 0.7 })) continue;
      // Dark cloth in front of a dark building is nobody.
      const chest = { ...head, y: head.y - 0.5 };
      const sky = [head, chest].filter((q) => {
        const dir = norm(v3(q.x - eye.x, q.y - eye.y, q.z - eye.z));
        return h.world.raycast(mad(q, dir, 0.6), dir, 400) === null;
      }).length;
      if (v + sky <= value) continue;
      value = v + sky;
      best = map.rep[k]!;
    }
    return best;
  }

  private count(kind: UnitKind): number {
    const { h } = this;
    const waiting = this.arrivals.filter((a) => a.kind === kind).length;
    if (kind === 'kestrel') return h.kestrels.filter((k) => k.flying).length + waiting;
    return h.units.filter((u) => u.kind === kind && this.counts(u)).length + waiting;
  }

  /** Somebody who can still matter to the runner soon. A warden at a door three streets away is part of the city. */
  private counts(u: Unit): boolean {
    if (u.out) return false;
    const d = dist(u.com, this.h.player.position);
    return u.kind === 'marksman' || d < (this.aheadOf(u.com) > 0.2 ? 65 : 38);
  }

  /** Decides whom to send next, if anybody. */
  private call(): void {
    const { h } = this;
    this.nextAt = h.tick + secs(h.rng.range(...h.rules.director.cadence));
    const act = (h.act - 1) as 0 | 1 | 2;
    const { rules } = h;
    // Nobody comes while there is quiet, but those who will be there when it ends set out before.
    if (h.outcome || (this.phase === 'rest' && this.phaseT < this.restFor - 9)) return;
    if (h.runnerHealth.value < 0.35 && !rules.director.merciless) return;
    // Nobody sends help to a place where nothing has happened.
    if (h.net.heardAt < 0 && h.seconds < 75) return;
    const total = h.units.filter((u) => this.counts(u)).length + this.arrivals.length;
    if (this.full() || this.arrivals.length >= 3) return;
    const missing = Math.min(rules.strength[act], rules.roof) - total;
    const equipment = (this.count('kestrel') > 0 ? 1 : 0) + (this.count('marksman') > 0 ? 1 : 0);
    const room = rules.director.combine || equipment === 0;
    if (this.count('kestrel') < rules.kestrels[act] && room && h.tick >= h.kestrelReady && h.rng.next() < 0.5) {
      this.order('kestrel', 0);
      return;
    }
    if (this.count('marksman') < rules.marksmen[act] && room && h.rng.next() < 0.45) {
      this.order('marksman', 0);
      return;
    }
    if (missing <= 0) return;
    if (this.count('interceptor') < rules.interceptors[act]) {
      this.order('interceptor', 0);
      if (missing > 1 && h.rng.next() < 0.6) this.order('interceptor', 0);
      return;
    }
    const foam = rules.foam[act] && h.rng.next() < 0.45 ? 2 : 0;
    this.order('warden', foam);
    if (missing > 1) this.order('warden', 0);
  }

  /** Finds a door or a street for somebody and lets the radio say so. */
  private order(kind: UnitKind, foam: number, now = false): void {
    const { h } = this;
    const over = kind === 'interceptor' || kind === 'warden' ? this.approach(kind) : null;
    const how = kind === 'kestrel' ? 'launch' : !over && kind === 'warden' && h.rng.next() < 0.5 ? 'van' : 'stair';
    const cell = kind === 'kestrel' ? 0 : over ? over.cell : this.place(kind, how);
    if (cell < 0) return;
    const wait = over ? over.seconds : kind === 'warden' ? h.rng.range(5, 10) : h.rng.range(7, 14);
    const due = h.tick + (now ? 60 : secs(wait));
    this.arrivals.push({ due, kind, how, cell, door: over && { at: over.door, tick: h.tick + secs(1.5) }, foam, tries: 0 });
    const coming = (): boolean => this.arrivals.some((a) => a.kind === kind);
    if (kind === 'interceptor') h.speech.say(h.tick, 'net_state', 'net', ['roofteam'], () => coming() || h.units.some((u) => u.kind === kind && !u.out));
    if (kind === 'warden' && how === 'van' && this.aheadOf(h.map.grid.at(cell)) > 0.3) h.speech.say(h.tick, 'net_state', 'net', ['vans'], () => true);
    const step = foam > 0 ? 'foam' : kind;
    if (step !== 'warden' && !this.escalated.has(step)) {
      this.escalated.add(step);
      h.speech.say(h.tick, 'to_units', 'controller', [step === 'interceptor' ? 'interceptors' : step], () => true);
    }
  }

  private aheadOf(p: V3): number {
    const { h } = this;
    const at = h.player.position;
    return dot(norm(v3(p.x - at.x, 0, p.z - at.z)), norm(v3(h.goal.position.x - at.x, 0, h.goal.position.z - at.z)));
  }

  /**
   * A place beside or ahead of the runner, out of sight, to which somebody can have come on foot from a real door in
   * the time that it takes them. The walk itself is not simulated, but it is paid for.
   */
  private approach(kind: 'interceptor' | 'warden'): { cell: number; seconds: number; door: V3 } | null {
    const { h } = this;
    const { map } = h;
    const p = h.player.position;
    const v = h.player.velocity;
    const mover = kind === 'warden' ? WARDEN : INTERCEPTOR;
    const from = map.locate(mad(p, v, 0.8));
    if (from < 0) return null;
    const good: { k: number; v: number; from: V3; on: number }[] = [];
    const next = this.way();
    // On an ordinary day they come from beside and behind. A service that works out ways comes from in front.
    for (const t of h.rules.director.ahead ? [8, 13] : [4, 9]) {
      const on = next.find((x) => x.t >= t);
      if (on) this.around(on.k, good, on.k, 10, 45);
    }
    good.sort((a, b) => b.v - a.v || a.k - b.k);
    const way = map.flood(from, RUNNER, 16);
    const doors = new Map(h.doors.map((c) => [map.of[c]!, c]));
    let tried = 0;
    let best: { cell: number; seconds: number; door: V3 } | null = null;
    let value = -Infinity;
    for (const { k, v } of good) {
      const at = map.grid.at(map.rep[k]!);
      if (distH(at, p) < 18 || h.shown(at)) continue;
      if (++tried > 5) break;
      const { time, order } = map.flood(map.rep[k]!, mover, 26);
      const door = order.find((q) => doors.has(q));
      if (door === undefined) continue;
      // Somebody who cannot get to where the runner may be is a face on another roof. One of those is enough.
      if (kind === 'interceptor' && !way.order.some((q) => way.time[q]! > 3 && time[q]! < way.time[q]! + 4)) continue;
      if (v - time[door]! * 0.05 <= value) continue;
      // Down is not up: the walk has to work in the direction in which it is walked.
      const walk = map.eta(doors.get(door)!, map.rep[k]!, mover);
      if (v - walk * 0.05 <= value) continue;
      value = v - walk * 0.05;
      best = { cell: map.rep[k]!, seconds: 2.5 + walk, door: map.grid.at(doors.get(door)!) };
    }
    return best;
  }

  /** A cell where somebody can appear without the runner seeing it. */
  private place(kind: UnitKind, how: Arrival['how']): number {
    const { h } = this;
    const p = h.player.position;
    const { grid } = h.map;
    const far = kind === 'marksman' ? [70, 190] : kind === 'interceptor' ? [28, 80] : [35, 110];
    let best = -1;
    let value = -Infinity;
    const consider = (cell: number): void => {
      const at = grid.at(cell);
      const d = distH(at, p);
      if (d < far[0]! || d > far[1]!) return;
      const ahead = this.aheadOf(at);
      if (!h.rules.director.ahead && ahead > 0.35 && kind !== 'marksman') return;
      const v = (h.rules.director.ahead ? ahead * 0.8 : -ahead * 0.5) - Math.abs(d - (far[0]! + far[1]!) * 0.45) * 0.01 + h.rng.next() * 0.9;
      if (v > value && !h.shown(at)) {
        value = v;
        best = cell;
      }
    };
    if (how === 'stair') for (const cell of h.doors) consider(cell);
    else {
      for (let i = 0; i < 60; i++) {
        const a = h.rng.range(0, 2 * Math.PI);
        const r = h.rng.range(far[0]!, far[1]!);
        const col = grid.columnAt(p.x + M.cos(a) * r, p.z + M.sin(a) * r);
        if (col < 0) continue;
        const cell = grid.start[col + 1]! - 1;
        if (cell >= grid.start[col]! && grid.sky[cell] && grid.room[cell]! >= 4 && grid.y[cell]! < h.streetY(grid.at(cell)) + 1.5) consider(cell);
      }
    }
    return best;
  }

  private receive(): void {
    const { h } = this;
    for (let i = this.arrivals.length - 1; i >= 0; i--) {
      const a = this.arrivals[i]!;
      if (a.door && a.door.tick <= h.tick) {
        h.events.push({ type: 'door', tick: h.tick, at: a.door.at });
        a.door = null;
      }
      if (a.due > h.tick) continue;
      if (this.phase === 'rest' && h.net.heardAt >= 0 && this.phaseT < this.restFor - 3) {
        a.due = h.tick + secs(Math.max(0.5, this.restFor - this.phaseT - 2));
        continue;
      }
      if (a.kind === 'kestrel') {
        this.arrivals.splice(i, 1);
        const at = this.sky();
        if (at) {
          h.launchKestrel(at);
          this.note('kestrel', 'launch', at);
        }
        continue;
      }
      const at = h.map.grid.at(a.cell);
      const d = distH(at, h.player.position);
      if (h.shown(at) || d < 14 || d > 200) {
        // Somebody is looking at the door, or the runner has moved on. Use another one.
        const over = a.kind === 'interceptor' || a.kind === 'warden' ? this.approach(a.kind) : null;
        a.tries++;
        if (over) {
          a.cell = over.cell;
          a.door = { at: over.door, tick: h.tick + 60 };
          a.due = h.tick + secs(over.seconds);
          if (a.tries < 12) continue;
        }
        const other = this.place(a.kind, a.how);
        if (other < 0 && a.tries < 12) {
          a.due = h.tick + 90;
          continue;
        }
        if (other < 0) {
          this.arrivals.splice(i, 1);
          continue;
        }
        a.cell = other;
      }
      this.arrivals.splice(i, 1);
      const unit = h.join(a.kind as HumanKind, a.cell, a.how as 'stair' | 'van', a.foam);
      this.note(a.kind, a.how, h.map.grid.at(a.cell));
      if (a.kind === 'marksman') {
        const perch = h.perchNear(unit);
        unit.order = { kind: 'perch', cell: perch >= 0 ? perch : a.cell, until: Infinity, since: h.tick };
      } else if (h.net.track && h.net.alarm !== 'quiet') {
        // They were told on the way what everybody else knows.
        const cell = h.map.locate(h.net.track.at);
        if (cell >= 0) unit.order = { kind: 'press', cell, until: h.tick + secs(8), since: h.tick };
      }
    }
  }

  /** A point in the air from which a drone can come without being born in front of the runner. */
  private sky(): V3 | null {
    const { h } = this;
    const p = h.player.position;
    for (let i = 0; i < 24; i++) {
      const a = h.rng.range(0, 2 * Math.PI);
      const r = h.rng.range(115, 165);
      const at = v3(p.x + M.cos(a) * r, p.y + 6 - i * 0.7, p.z + M.sin(a) * r);
      if (!h.world.clear(h.player.eye, at) && !h.world.blocked(at, at, 0.6)) return at;
    }
    return null;
  }

  private note(kind: UnitKind, how: string, at: V3): void {
    const { h } = this;
    this.record.push({ tick: h.tick, kind, how, distance: distH(at, h.player.position), seen: kind === 'kestrel' ? h.world.clear(h.player.eye, at) : h.shown(at) });
  }

  /** People far behind go home, unseen. Their places can be filled ahead. */
  private recycle(): void {
    const { h } = this;
    if (h.tick % 120 !== 5) return;
    const p = h.player.position;
    for (const u of [...h.units]) {
      const d = distH(u.com, p);
      const waiting = u.order === null && !u.out && this.aheadOf(u.com) > 0;
      // Left behind on some roof, out of sight: others take over ahead.
      const lost = d > 50 && !u.sees && this.aheadOf(u.com) < -0.2;
      if (u.out ? d < 90 : d < (waiting ? 230 : 125) && !lost && !(d > 70 && u.noWay > 2)) continue;
      if (u.kind === 'marksman' && !u.out && d < 260) continue;
      if (h.shown(mad(u.com, v3(0, 1, 0), -0.98))) continue;
      h.dismiss(u);
    }
    for (const k of [...h.kestrels]) {
      if (!k.flying && distH(k.position, p) > 60 && !h.shown(k.position)) h.kestrels.splice(h.kestrels.indexOf(k), 1);
    }
  }

  private full(): boolean {
    const { h, arrivals } = this;
    // Bodies cost time and memory wherever they stand. And the menu says how many are after the runner at most.
    return h.units.length + arrivals.length >= 17 || h.units.filter((u) => !u.out).length + arrivals.length >= h.rules.strength[2];
  }

  /** Whether there is a body left for one more of this kind. Otherwise somebody whom nobody misses goes home. */
  private spare(kind: HumanKind): boolean {
    const { h } = this;
    const p = h.player.position;
    const all = h.units.filter((u) => u.kind === kind);
    if (all.length < CROWD[kind] && !this.full()) return true;
    const idle = (all.length < CROWD[kind] ? h.units : all).filter((u) => distH(u.com, p) > 45 && !u.sees && !h.shown(mad(u.com, v3(0, 1, 0), -0.98))).sort((a, b) => distH(b.com, p) - distH(a.com, p) || a.id - b.id)[0];
    if (!idle) return false;
    h.dismiss(idle);
    return true;
  }

  /**
   * Somebody comes round a corner of the street, from the side on which nobody is yet. There are officers at every
   * junction today. On the mole they come from behind and run.
   */
  private closeIn(behind: boolean): void {
    const { h } = this;
    const { map } = h;
    const p = h.player.position;
    const here = map.locate(p);
    const v = h.player.velocity;
    if (here < 0 || h.seconds < 20) return;
    // Whoever has been left behind on the street no longer closes anything.
    const left = (u: Unit): boolean => !behind && distH(u.com, p) > 20 && dot(sub(u.com, p), v) < 0;
    const near = h.units.filter((u) => u.able && distH(u.com, p) < 60 && Math.abs(u.com.y - p.y) < 5 && !left(u));
    if (near.length >= (behind ? 2 : h.rules.street)) return;
    const runners = near.filter((u) => u.kind === 'interceptor').length;
    const kind = behind || near.length - runners > runners ? 'interceptor' : 'warden';
    const heading = yawOf(Math.hypot(v.x, v.z) > 1 ? v : sub(h.goal.position, p));
    const side = (q: V3): number => Math.floor((wrapAngle(yawOf(sub(q, p)) - heading) + Math.PI * 1.25) / (Math.PI / 2)) % 4;
    const taken = new Set(near.map((u) => side(u.com)));
    const good: { k: number; v: number }[] = [];
    for (let k = 0; k < map.count; k++) {
      const c = map.centre[k]!;
      if (Math.abs(c.x - p.x) > 62 || Math.abs(c.z - p.z) > 62 || map.size[k]! < 12 || !(h.low(c) || behind)) continue;
      const d = distH(c, p);
      const s = side(c);
      if (d < 22 || d > 62 || (behind && s !== 0)) continue;
      good.push({ k, v: (taken.has(s) ? 0 : 1) + (s === 2 ? 0.3 : 0) - Math.abs(d - 32) * 0.012 + h.rng.next() * 0.4 });
    }
    good.sort((a, b) => b.v - a.v || a.k - b.k);
    for (const { k } of good.slice(0, 14)) {
      const at = map.grid.at(map.rep[k]!);
      if (h.shown(at) || map.eta(map.rep[k]!, here, kind === 'warden' ? WARDEN : INTERCEPTOR) > 14) continue;
      if (!this.spare(kind)) return;
      // "Close the doors ahead of them, please. The foam will do."
      const u = h.join(kind, map.rep[k]!, 'van', kind === 'warden' && side(at) === 2 && h.rules.foam[(h.act - 1) as 0 | 1 | 2] ? 1 : 0);
      u.order = { kind: 'press', cell: here, until: h.tick + secs(8), since: h.tick };
      this.note(kind, 'van', at);
      if (!behind) h.speech.say(h.tick, 'net_state', 'net', ['vans'], () => h.ground === 'street');
      return;
    }
  }

  /** Marksmen who have had the railway in view since the morning, placed before the runner gets to where they can see. The avenue gets one when it has been used for too long. */
  private overlook(): void {
    const { h } = this;
    const { map } = h;
    if (h.outcome || h.rules.deck === 0) return;
    const p = h.player.position;
    const v = h.player.velocity;
    const street = h.overlooked && h.ground === 'street';
    const watched = (c: V3): boolean => (street ? h.low(c) : h.groundAt(c) === 'deck');
    const on = h.overlooked && lenH(v) > 1 ? [35, 60, 90].map((d) => mad(p, norm(v3(v.x, 0, v.z)), d)) : this.way().filter((x) => x.t > 6 && x.t < 26).map((x) => map.centre[x.k]!);
    const track = on.filter(watched).map((c) => ({ ...c, y: c.y + 1 }));
    const mid = track[track.length >> 1];
    if (!mid) return;
    const good: { k: number; v: number }[] = [];
    const sees = (from: V3): number => track.filter((q) => h.world.clear({ ...from, y: from.y + 1.1 }, q)).length / track.length;
    if (h.units.filter((u) => u.kind === 'marksman' && u.able && distH(u.com, mid) < 150 && sees({ ...u.com, y: u.com.y - 0.98 }) > 0.3).length >= (h.exposed > 12 ? h.rules.deck : 1)) return;
    for (let k = 0; k < map.count; k++) {
      const c = map.centre[k]!;
      const d = distH(c, mid);
      if (d < 45 || d > 130 || c.y < mid.y || map.size[k]! < 8 || !map.grid.sky[map.rep[k]!] || distH(c, p) < 40) continue;
      good.push({ k, v: Math.min(1, (c.y - mid.y) * 0.05) - Math.abs(d - 75) * 0.012 + h.rng.next() * 0.5 });
    }
    good.sort((a, b) => b.v - a.v || a.k - b.k);
    for (const { k } of good.slice(0, 40)) {
      const at = map.grid.at(map.rep[k]!);
      if (h.shown(at) || sees(at) < 0.5) continue;
      if (!this.spare('marksman')) return;
      const u = h.join('marksman', map.rep[k]!, 'post', 0);
      u.order = { kind: 'perch', cell: map.rep[k]!, until: Infinity, since: h.tick };
      this.note('marksman', 'post', at);
      return;
    }
  }

  /** How far along the present leg the runner is, 0..1. */
  progress(): number {
    return clamp(1 - distH(this.h.player.position, this.h.goal.position) / Math.max(1, this.h.legLength), 0, 1);
  }
}

