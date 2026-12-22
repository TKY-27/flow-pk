import * as M from '../../core/exact';
import { RUNNER } from '../nav/links';
import { clamp, clamp01, dist, distH, dot, mad, norm, v3, type V3 } from '../vec';
import type { HumanKind, UnitKind } from './contract';
import type { Hunt } from './hunt';

const secs = (s: number): number => Math.round(s * 120);

interface Arrival {
  due: number;
  kind: UnitKind;
  how: 'stair' | 'van' | 'launch';
  cell: number;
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
  private restFor = 0;
  private readonly arrivals: Arrival[] = [];
  private nextAt = 0;
  private started = false;
  private escalated = new Set<UnitKind | 'foam'>();
  /** For the plausibility report: distance of every arrival, and whether the runner could see it. */
  readonly record: { tick: number; kind: UnitKind; how: string; distance: number; seen: boolean }[] = [];
  private turnAt = 0;
  /** Seconds of running left to the last roof, by a good runner's pace. */
  private away = Infinity;

  constructor(private readonly h: Hunt) {
    this.restFor = 12;
  }

  add(amount: number): void {
    this.stress = clamp01(this.stress + amount);
  }

  step(): void {
    const { h } = this;
    if (!this.started) {
      this.started = true;
      this.populate();
    }
    if (h.tick % 12 !== 5) return;
    const dt = 0.1;
    this.phaseT += dt;
    // What presses on somebody who runs: eyes, steps behind, a dot on the chest, hands, wounds.
    const seers = h.units.filter((u) => u.able && u.sees);
    const close = seers.filter((u) => u.intent !== 'post' && dist(u.com, h.player.position) < 28).length;
    const aimed = h.units.some((u) => u.laser !== null || (u.intent === 'shoot' && u.sees));
    const eyes = seers.length + h.kestrels.filter((k) => k.sees).length;
    const rise = Math.min(3, close) * 0.045 + (eyes > 0 ? 0.012 : 0) + (aimed ? 0.06 : 0) + (h.holds.length > 0 ? 0.15 : 0) + (h.runnerHealth.value < 0.4 ? 0.03 : 0);
    this.stress = clamp01(this.stress + dt * (rise - (eyes > 0 ? 0.012 : 0.04)));
    this.breathe();
    this.story();
    this.recycle();
    if (h.tick >= this.nextAt) this.call();
    this.receive();
  }

  /** Pressure rises, peaks and lets go. Without the letting go there is no rising. */
  private breathe(): void {
    const { h } = this;
    const d = h.rules.director;
    const weak = h.runnerHealth.value < 0.35 && !d.merciless;
    const turn = (phase: Director['phase']): void => {
      this.phase = phase;
      this.phaseT = 0;
      if (phase !== 'rest') return;
      this.restFor = h.rng.range(d.rest[0], d.rest[1]) * (h.act === 3 ? 0.55 : 1);
      // A new wave has to earn its peak again.
      this.stress = Math.min(this.stress, 0.35);
    };
    if (this.phase === 'rest' && this.phaseT > this.restFor && !weak) turn('build');
    else if (this.phase === 'build' && this.stress > 0.6) turn('peak');
    else if (this.phase === 'build' && this.phaseT > 90) turn('rest');
    else if (this.phase === 'peak' && (this.phaseT > d.peak || weak || (this.stress < 0.12 && this.phaseT > 15))) turn('rest');
    h.net.pressers = this.phase === 'rest' ? 1 : this.phase === 'build' ? 2 : h.rules.guns + 1;
  }

  /** Whether somebody may use this right now. */
  allows(what: 'gun' | 'foam' | 'tether'): boolean {
    if (this.phase === 'rest') return false;
    if (what === 'gun') return true;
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
        this.order('marksman', 0, true);
      }
    }
    if (heli.state === 'waved-off' && h.tick - this.turnAt > secs(14)) {
      heli.state = 'holding';
      heli.site = second.id;
      heli.remaining = 540;
      h.goal = { site: second.id, position: { ...second.at } };
      h.act = 3;
      h.legLength = distH(p, second.at);
      // The last act comes soon, but a rest that is due is still taken.
      if (this.phase === 'rest') this.restFor = Math.min(this.restFor, this.phaseT + 12);
      say('turn-done');
    }
    if (h.act !== 3) return;
    const left = distH(p, second.at);
    if (heli.state === 'holding' || heli.state === 'waiting') heli.remaining = Math.max(0, heli.remaining - 0.1);
    if (left < 95 && !h.onMole) {
      h.onMole = true;
      say('mole');
    }
    // The pilot comes down when the runner is about a minute away, as the roofs go and not as the bird flies.
    if (heli.state === 'holding' && left < 160 && h.tick % 240 < 12) {
      const cell = h.map.grid.near(second.at, 3, 2, 2);
      this.away = h.map.eta(h.map.locate(p), cell, RUNNER);
    }
    if (heli.state === 'holding' && (this.away < 45 || left < 45)) {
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
    const wanted = Math.max(3, h.rules.strength[0]);
    let made = 0;
    const taken: V3[] = [];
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

  private count(kind: UnitKind): number {
    const { h } = this;
    const waiting = this.arrivals.filter((a) => a.kind === kind).length;
    if (kind === 'kestrel') return h.kestrels.filter((k) => k.flying).length + waiting;
    return h.units.filter((u) => !u.out && u.kind === kind).length + waiting;
  }

  /** Decides whom to send next, if anybody. */
  private call(): void {
    const { h } = this;
    this.nextAt = h.tick + secs(h.rng.range(...h.rules.director.cadence));
    const act = (h.act - 1) as 0 | 1 | 2;
    const { rules } = h;
    if (this.phase === 'rest' || h.outcome) return;
    if (h.runnerHealth.value < 0.35 && !rules.director.merciless) return;
    // Nobody sends help to a place where nothing has happened.
    if (h.net.heardAt < 0 && h.seconds < 75) return;
    const total = h.units.filter((u) => !u.out).length + this.arrivals.length;
    const missing = rules.strength[act] - total;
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
    const how = kind === 'kestrel' ? 'launch' : kind === 'warden' && h.rng.next() < 0.5 ? 'van' : 'stair';
    const cell = kind === 'kestrel' ? 0 : this.place(kind, how);
    if (cell < 0) return;
    const wait = kind === 'warden' ? h.rng.range(5, 10) : h.rng.range(7, 14);
    this.arrivals.push({ due: h.tick + (now ? 60 : secs(wait)), kind, how, cell, foam, tries: 0 });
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
      if (a.due > h.tick) continue;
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
      if (h.shown(at) || d < 22 || d > 200) {
        // Somebody is looking at the door, or the runner has moved on. Use another one.
        const other = this.place(a.kind, a.how);
        a.tries++;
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
      if (u.out ? d < 90 : d < (waiting ? 230 : 125) && !(d > 70 && u.noWay > 2)) continue;
      if (u.kind === 'marksman' && !u.out && d < 260) continue;
      if (h.shown(mad(u.com, v3(0, 1, 0), -0.98))) continue;
      h.dismiss(u);
    }
    for (const k of [...h.kestrels]) {
      if (!k.flying && distH(k.position, p) > 60 && !h.shown(k.position)) h.kestrels.splice(h.kestrels.indexOf(k), 1);
    }
  }

  /** How far along the present leg the runner is, 0..1. */
  progress(): number {
    return clamp(1 - distH(this.h.player.position, this.h.goal.position) / Math.max(1, this.h.legLength), 0, 1);
  }
}

