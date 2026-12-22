import type { CollisionWorld } from '../../src/sim/collision';
import type { NavMap } from '../../src/sim/nav/graph';
import { Player } from '../../src/sim/player';
import type { Difficulty, HuntEvent, Outcome } from '../../src/sim/pursuit/contract';
import { Hunt } from '../../src/sim/pursuit/hunt';
import { dist, lenH, type V3 } from '../../src/sim/vec';
import { RunnerBot, SKILLS } from '../../src/sim/pursuit/bot';

export interface Place {
  world: CollisionWorld;
  map: NavMap;
  spawn: V3;
  sites: { id: string; at: V3 }[];
  lines?: { a: V3; b: V3 }[];
  panes?: { centre: V3; normal: V3; half: [number, number] }[];
}

export interface Frame {
  t: number;
  runner: [number, number, number];
  health: number;
  alarm: string;
  phase: string;
  stress: number;
  units: { id: number; kind: string; x: number; y: number; z: number; intent: string; sees: boolean; state: string; out: boolean }[];
  kestrels: { id: number; x: number; z: number; y: number; intent: string }[];
}

export interface Report {
  seed: number;
  difficulty: Difficulty;
  skill: string;
  outcome: Outcome | 'time';
  seconds: number;
  act: number;
  /** Share of the run under pressure: seen by somebody within 25 m. */
  pressure: number;
  seen: number;
  quiet: number;
  health: number;
  minHealth: number;
  shots: number;
  hits: number;
  /** Strings of shots at the runner that began without a call. */
  unwarned: number;
  /** Rounds that hit although the shooter had seen the runner for less than half a second. */
  snap: number;
  falls: number;
  fatalFalls: number;
  takedowns: number;
  escapes: number;
  grabs: number;
  arrivals: number;
  /** Arrivals that the runner could have seen. Must be 0. */
  seenArrivals: number;
  nearestArrival: number;
  /** Seconds during which a unit wanted to move and did not get anywhere. */
  stuck: number;
  unitSeconds: number;
  noWay: number;
  refusals: number;
  collisions: number;
  winded: number;
  speech: Record<string, number>;
  strikes: Record<string, number>;
  moments: Record<string, number>;
  events: Record<string, number>;
  msPerTick: number;
  worstMs: number;
  peakUnits: number;
  score: number;
  kinds: Record<string, number>;
  hash: number;
}

/** One run from start to end, by a bot of a given skill. */
export function runHunt(place: Place, seed: number, difficulty: Difficulty, skill: keyof typeof SKILLS, limit = 900, each?: (h: Hunt, events: readonly { type: string }[]) => void, frames?: Frame[], peace = false): Report {
  const player = new Player(place.world, { at: place.spawn, seed, yaw: -Math.PI / 2 });
  const hunt = new Hunt({ world: place.world, player, map: place.map, seed, difficulty, sites: place.sites, layout: { lines: place.lines, panes: place.panes } });
  const bot = new RunnerBot(hunt, SKILLS[skill], seed);
  const r: Report = {
    seed, difficulty, skill, outcome: 'time', seconds: 0, act: 1, pressure: 0, seen: 0, quiet: 0, health: 1, minHealth: 1, shots: 0, hits: 0, unwarned: 0, snap: 0,
    falls: 0, fatalFalls: 0, takedowns: 0, escapes: 0, grabs: 0, arrivals: 0, seenArrivals: 0, nearestArrival: Infinity, stuck: 0, unitSeconds: 0, noWay: 0, refusals: 0,
    collisions: 0, winded: 0, speech: {}, strikes: {}, moments: {}, events: {}, msPerTick: 0, worstMs: 0, peakUnits: 0, score: 0, kinds: {}, hash: 2166136261,
  };
  const marks = new Map<number, { at: V3; tick: number }>();
  const warned = new Map<number, number>();
  let spent = 0;
  const slowest: number[] = [];
  while (!hunt.outcome && hunt.seconds < limit) {
    const { input, action } = bot.frame();
    const before = performance.now();
    hunt.step(input, action);
    // Nobody about: what the runner alone can do on this ground.
    if (peace) hunt.units.length = hunt.kestrels.length = 0;
    const ms = performance.now() - before;
    spent += ms;
    if (hunt.tick > 240) slowest.push(ms);
    const events = hunt.drain();
    each?.(hunt, events);
    for (const e of events) count(r, hunt, e as HuntEvent, warned);
    const near = hunt.units.some((u) => u.sees && dist(u.com, player.position) < 25);
    const seen = hunt.units.some((u) => u.sees) || hunt.kestrels.some((k) => k.sees);
    if (near) r.pressure++;
    if (seen) r.seen++;
    if (hunt.net.alarm === 'quiet') r.quiet++;
    r.minHealth = Math.min(r.minHealth, hunt.runnerHealth.value);
    r.peakUnits = Math.max(r.peakUnits, hunt.units.filter((u) => !u.out).length + hunt.kestrels.length);
    if (hunt.tick % 60 === 0) {
      for (const u of hunt.units) {
        if (!u.able) {
          marks.delete(u.id);
          continue;
        }
        r.unitSeconds += 0.5;
        const wants = u.driver.state === 'going' && u.stagger <= 0 && u.resting <= 0 && u.duck <= 0 && !['shoot', 'grapple', 'help'].includes(u.intent) && !['refuse', 'listen', 'kneel', 'reach', 'foam'].includes(u.gesture);
        const m = marks.get(u.id);
        if (!wants || !m || dist(m.at, u.com) > 0.5) marks.set(u.id, { at: { ...u.com }, tick: hunt.tick });
        else if (hunt.tick - m.tick > 300) r.stuck += 0.5;
      }
      const p = player.position;
      for (const x of [p.x, p.y, p.z, hunt.runnerHealth.value, hunt.units.length, ...hunt.units.flatMap((u) => [u.com.x, u.com.z])]) r.hash = Math.imul(r.hash ^ Math.round(x * 1000), 16777619) >>> 0;
    }
    if (frames && hunt.tick % 30 === 0) frames.push(frame(hunt));
  }
  slowest.sort((a, b) => a - b);
  r.outcome = hunt.outcome ?? 'time';
  r.seconds = hunt.seconds;
  r.act = hunt.act;
  r.pressure /= hunt.tick;
  r.seen /= hunt.tick;
  r.quiet /= hunt.tick;
  r.health = hunt.runnerHealth.value;
  const s = hunt.snapshot();
  r.takedowns = s.stats.takedowns;
  r.escapes = s.stats.escapes;
  r.score = s.score.total;
  for (const a of hunt.director.record) {
    r.arrivals++;
    r.kinds[a.kind] = (r.kinds[a.kind] ?? 0) + 1;
    if (a.seen) r.seenArrivals++;
    r.nearestArrival = Math.min(r.nearestArrival, a.distance);
  }
  r.msPerTick = spent / hunt.tick;
  r.worstMs = slowest[Math.floor(slowest.length * 0.999)] ?? 0;
  return r;
}

function count(r: Report, h: Hunt, e: HuntEvent, warned: Map<number, number>): void {
  r.events[e.type] = (r.events[e.type] ?? 0) + 1;
  if (e.type === 'speech') {
    r.speech[e.pool] = (r.speech[e.pool] ?? 0) + 1;
    if (e.pool === 'fire_warning' && e.unit !== null) warned.set(e.unit, e.tick);
  } else if (e.type === 'shot' && e.by !== 'runner') {
    r.shots++;
    const u = h.units.find((x) => x.id === e.by);
    // A string of shots counts as warned from its first call until the gun has been quiet for five seconds.
    if (u?.kind === 'warden') {
      if (e.tick - (warned.get(e.by) ?? -1e9) > 5 * 120) r.unwarned++;
      warned.set(e.by, e.tick);
    }
    // Hit by somebody who had hardly seen the runner: nobody could have reacted to that.
    if (u && u.watch < 0.5 && h.score.stats.hitsOnRunner > r.hits) r.snap++;
  } else if (e.type === 'strike') r.strikes[e.kind] = (r.strikes[e.kind] ?? 0) + 1;
  else if (e.type === 'moment') r.moments[e.kind] = (r.moments[e.kind] ?? 0) + 1;
  else if (e.type === 'hurt' && e.cause === 'round') {
    r.hits++;
  } else if (e.type === 'hold' && e.phase === 'start') r.grabs++;
  else if (e.type === 'reaction') {
    if (e.kind === 'refuse') r.refusals++;
    if (e.kind === 'collide') r.collisions++;
    if (e.kind === 'winded') r.winded++;
  } else if (e.type === 'unit-body' && e.event.type === 'landing' && (e.event.result === 'hard' || e.event.result === 'fatal')) {
    r.falls++;
    if (e.event.impact > 11.5) r.fatalFalls++;
  }
}

function frame(h: Hunt): Frame {
  const p = h.player.position;
  return {
    t: h.seconds,
    runner: [p.x, p.y - 0.98, p.z],
    health: h.runnerHealth.value,
    alarm: h.net.alarm,
    phase: h.director.phase,
    stress: h.director.stress,
    units: h.units.map((u) => ({ id: u.id, kind: u.kind, x: u.com.x, y: u.com.y - 0.98, z: u.com.z, intent: u.inside ? 'inside' : u.intent, sees: u.sees, state: u.state, out: u.out })),
    kestrels: h.kestrels.map((k) => ({ id: k.id, x: k.position.x, y: k.position.y, z: k.position.z, intent: k.intent })),
  };
}

export const speedOf = (h: Hunt): number => lenH(h.player.velocity);
