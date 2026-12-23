import * as M from '../../core/exact';
import { DT, type SimEvent } from '../contract';
import type { Player } from '../player';
import { clamp, clamp01, lenH, type V3 } from '../vec';
import type { RunStats, Score, StrikeKind } from './contract';

/** Verbs that say something about style, and how much. */
const WORTH: Record<string, number> = {
  precision: 2, stride: 1.5, 'speed-vault': 1, kong: 2, 'dash-vault': 2, 'lazy-vault': 1, 'wall-run': 2, 'wall-kick': 3, 'wall-climb': 1.5,
  'cat-leap': 2, roll: 1.5, slide: 1, swing: 2.5, zipline: 2, jump: 1, catch: 1,
};
/** Median successful run, seconds. The time score is 500 there. */
const PAR = 750;

/** Watches the run and turns it into numbers at any moment. Nothing here changes play. */
export class ScoreKeeper {
  readonly stats: RunStats = {
    topSpeed: 0, meanSpeed: 0, highestAltitude: 0, longestDrop: 0, longestGap: 0, secondsStill: 0, secondsSeen: 0, timesSeen: 0,
    timesLost: 0, shotsAtRunner: 0, hitsOnRunner: 0, shotsFired: 0, takedowns: 0, escapes: 0, damageTaken: 0, verbs: {},
  };
  private seconds = 0;
  private distance = 0;
  private style = 0;
  private evasion = 0;
  /** Flow is speed without interruption: rises while moving well, drops when stopped or stumbling. */
  private flow = 0;
  private flowSum = 0;
  private last: V3 | null = null;
  private takeoff: V3 | null = null;
  private recent: string[] = [];

  step(player: Player, seen: boolean, altitude: number): void {
    const v = lenH(player.velocity);
    this.seconds += DT;
    this.distance += v * DT;
    const s = this.stats;
    s.topSpeed = Math.max(s.topSpeed, v);
    s.meanSpeed = this.distance / this.seconds;
    s.highestAltitude = Math.max(s.highestAltitude, altitude);
    if (v < 0.5) s.secondsStill += DT;
    if (seen) s.secondsSeen += DT;
    const target = clamp01((v - 1.5) / 4.5);
    this.flow += (target - this.flow) * DT * (target > this.flow ? 0.35 : 0.9);
    this.flowSum += this.flow * DT;
  }

  move(e: SimEvent): void {
    const s = this.stats;
    if (e.type === 'verb') {
      s.verbs[e.verb] = (s.verbs[e.verb] ?? 0) + 1;
      const worth = WORTH[e.verb] ?? 0;
      if (worth === 0) return;
      // The same thing over and over is not style.
      const again = this.recent.filter((v) => v === e.verb).length;
      this.style += worth / (1 + again);
      this.recent.push(e.verb);
      if (this.recent.length > 8) this.recent.shift();
    } else if (e.type === 'takeoff') {
      this.takeoff = e.point;
      this.style += e.quality * 0.4;
    } else if (e.type === 'landing') {
      s.longestDrop = Math.max(s.longestDrop, e.drop);
      if (this.takeoff) s.longestGap = Math.max(s.longestGap, Math.hypot(e.point.x - this.takeoff.x, e.point.z - this.takeoff.z));
      this.takeoff = null;
    } else if (e.type === 'stumble') this.flow *= 0.6;
  }

  struck(kind: StrikeKind): void {
    this.style += kind === 'punch' || kind === 'shoulder' ? 1 : 4;
  }
  seen(): void {
    this.stats.timesSeen++;
  }
  lost(): void {
    this.stats.timesLost++;
    this.evasion += 3;
  }
  escaped(): void {
    this.stats.escapes++;
    this.evasion += 4;
  }
  whiz(): void {
    this.evasion += 0.6;
  }

  score(health: number): Score {
    const t = Math.max(1, this.seconds);
    const minutes = t / 60;
    const time = 1000 * clamp01(PAR / (PAR + t) + (t < PAR ? ((PAR - t) / PAR) * 0.3 : 0));
    const flow = 1000 * clamp01((this.flowSum / t) * 1.15);
    const style = 1000 * (1 - M.exp(-this.style / minutes / 16));
    const unseen = 1 - this.stats.secondsSeen / t;
    const evasion = 1000 * clamp01(0.45 * unseen + 0.55 * (1 - M.exp(-this.evasion / 22)));
    const damage = 1000 * clamp(1 - this.stats.damageTaken / 2.5, 0, 1) * (health > 0 ? 1 : 0);
    const round = Math.round;
    return {
      seconds: t,
      distance: this.distance,
      time: round(time),
      flow: round(flow),
      style: round(style),
      evasion: round(evasion),
      damage: round(damage),
      total: round(time * 0.25 + flow * 0.25 + style * 0.2 + evasion * 0.2 + damage * 0.1),
    };
  }

  /** Metres since the last call, for progress. */
  moved(p: V3): number {
    const d = this.last ? Math.hypot(p.x - this.last.x, p.z - this.last.z) : 0;
    this.last = { ...p };
    return d;
  }
}
