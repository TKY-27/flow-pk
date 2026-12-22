import { Rng } from '../../src/core/rng';
import { Bot, SKILL } from '../../src/sim/bot';
import type { CollisionWorld } from '../../src/sim/collision';
import { DT, type PlayerSnapshot, type Verb } from '../../src/sim/contract';
import type { NavMap } from '../../src/sim/nav/graph';
import { Player, type PlayerOptions } from '../../src/sim/player';
import { Recorder, type Recording } from '../../src/sim/replay';
import { BODY } from '../../src/sim/tuning';
import { distH, type V3 } from '../../src/sim/vec';

/** Something a player would have cursed at, with the place to look at it. */
export interface Note {
  t: number;
  what: string;
  at: [number, number, number];
}

export interface LineResult {
  seed: number;
  skill: keyof typeof SKILL;
  area: 'roofs' | 'site' | 'lanes';
  seconds: number;
  /** Share of time above 4 m/s in any direction. */
  fast: number;
  presses: number;
  refusals: number;
  falls: number;
  /** Seconds spent in spells of more than one second without getting 0.4 m further. */
  stuck: number;
  lost: number;
  metres: number;
  /** Metres of the ways gained per second: speed that leads somewhere. */
  gained: number;
  verbs: Partial<Record<Verb, number>>;
  notes: Note[];
  usPerTick: number;
  recording: Recording;
}

const ANSWERS: ReadonlySet<Verb> = new Set<Verb>([
  'jump', 'standing-jump', 'precision', 'stride', 'step-vault', 'speed-vault', 'kong', 'dash-vault', 'lazy-vault', 'mount', 'wall-run', 'wall-kick',
  'wall-climb', 'cat-leap', 'mantle', 'climb-up', 'swing', 'zipline', 'ladder', 'catch',
]);

/** One line of `seconds` through the world: ways from the nav map, run by the bot with the skill of the seed. */
export function runLine(world: CollisionWorld, map: NavMap, seed: number, seconds: number, each?: (s: PlayerSnapshot) => void): LineResult {
  const rng = new Rng(seed * 101 + 7);
  const skill = (['expert', 'player', 'novice'] as const)[seed % 3]!;
  const { grid } = map;
  // Three lines in five start on a roof and go to another building, one runs through the unfinished house with its
  // stairs and scaffold, one starts in a lane or on the viaduct.
  const area = (['roofs', 'roofs', 'site', 'roofs', 'lanes'] as const)[seed % 5]!;
  const inSite = (p: V3): boolean => p.x > 469 && p.z > -267;
  const fits = (p: V3, sky: boolean): boolean =>
    area === 'roofs' ? p.y > 11 && sky && !inSite(p) : area === 'site' ? inSite(p) && p.y > 5 : p.y < 9 || (p.z < -334 && p.y > 15);
  const starts: number[] = [];
  for (let c = 0; c < grid.count; c++) if (grid.room[c]! >= 2 && fits(grid.at(c), grid.sky[c] === 1)) starts.push(c);
  const outside = (link: number): number => (map.links[link]!.kind === 'stair' ? 1e6 : 0);

  /** The top of whatever stands between two places, when it is higher than both. */
  const summit = (a: V3, b: V3): V3[] => {
    const n = Math.max(2, Math.ceil(distH(a, b) / 0.1));
    let best: V3 | null = null;
    for (let i = 1; i < n; i++) {
      const p = { x: a.x + ((b.x - a.x) * i) / n, y: Math.max(a.y, b.y) + 3, z: a.z + ((b.z - a.z) * i) / n };
      const hit = world.raycast(p, { x: 0, y: -1, z: 0 }, 12);
      if (hit && hit.point.y > Math.max(a.y, b.y) + 0.42 && (!best || hit.point.y > best.y)) best = { ...hit.point };
    }
    return best ? [best] : [];
  };

  /** A way of 25 to 110 m that stays out of the stair cores. */
  const wayFrom = (from: number): V3[] | null => {
    const reach = map.flood(from, 0, 40, outside);
    const far = reach.order.filter((k) => distH(map.centre[k]!, grid.at(from)) > 25 && reach.time[k]! < 40);
    for (let i = 0; i < 12 && far.length > 0; i++) {
      const pool = far.filter((k) => fits(map.centre[k]!, grid.sky[map.rep[k]!] === 1) || (area === 'lanes' && map.centre[k]!.y > 11));
      if (pool.length === 0) continue;
      const to = map.rep[rng.pick(pool)]!;
      const way = map.way(from, to, 0, outside);
      if (!way || way.stages.length === 0 || way.stages.some((s) => s.cross?.kind === 'stair')) continue;
      const up = (p: V3): V3 => ({ x: p.x, y: p.y + BODY.stand, z: p.z });
      return [up(grid.at(from)), ...way.stages.flatMap((s) => (s.cross ? [up(s.cross.off), ...summit(s.cross.off, s.at).map(up), up(s.at)] : [up(s.at)]))];
    }
    return null;
  };

  let start = -1;
  let course: V3[] | null = null;
  for (let i = 0; i < 40 && !course; i++) {
    start = rng.pick(starts);
    course = wayFrom(start);
  }
  if (!course) throw new Error(`seed ${seed}: no way found`);
  const options: PlayerOptions = { at: grid.at(start), yaw: 0, seed };
  options.yaw = Math.atan2(-(course[1]!.x - course[0]!.x), -(course[1]!.z - course[0]!.z));
  const player = new Player(world, options);
  const recorder = new Recorder(options);
  const bot = new Bot(world, seed, 26, SKILL[skill]);
  bot.follow(course);

  const out: LineResult = { seed, skill, area, seconds, fast: 0, presses: 0, refusals: 0, falls: 0, stuck: 0, lost: 0, metres: 0, gained: 0, verbs: {}, notes: [], usPerTick: 0, recording: recorder.recording };
  let t = 0;
  let spent = 0;
  let pressed = false;
  let asked = -1;
  let mark = { at: player.position, t: 0 };
  let last = player.position;
  let slow = 0;
  const note = (what: string): void => {
    const p = player.position;
    out.notes.push({ t: +t.toFixed(2), what, at: [+p.x.toFixed(1), +(p.y - BODY.stand).toFixed(1), +p.z.toFixed(1)] });
  };
  const endStuck = (): void => {
    if (t - mark.t > 1) {
      out.stuck += t - mark.t;
      note(`stuck ${(t - mark.t).toFixed(1)} s in ${player.verb}`);
    }
  };
  for (let tick = 1; tick <= seconds / DT; tick++) {
    t = tick * DT;
    if (bot.done > bot.length - 1.5 || bot.idle > 3.5) {
      if (bot.idle > 3.5) {
        out.lost++;
        note(`gave up ${(bot.length - bot.done).toFixed(0)} m before the goal`);
      }
      out.gained += bot.done;
      const here = map.locate(player.position);
      const next = here >= 0 ? wayFrom(here) : null;
      if (next) bot.follow(next);
      else out.gained -= bot.done;
      if (next) continue;
      if (bot.idle > 3.5) {
        note('no way on from here');
        out.seconds = t;
        break;
      }
    }
    const input = bot.frame(player);
    recorder.add(input);
    const before = performance.now();
    player.step(input);
    spent += performance.now() - before;
    if (input.jump && !pressed && (player.mode === 'ground' || player.mode === 'hang')) {
      out.presses++;
      asked = t;
    }
    pressed = input.jump;
    for (const e of player.drain()) {
      if (e.type === 'verb') {
        out.verbs[e.verb] = (out.verbs[e.verb] ?? 0) + 1;
        if (ANSWERS.has(e.verb)) asked = -1;
      } else if (e.type === 'landing' && (e.result === 'hard' || e.result === 'fatal')) {
        out.falls++;
        note(`${e.result} landing after ${e.drop.toFixed(1)} m`);
      } else if (e.type === 'stumble' && e.severity > 0.45) note(`stumble: ${e.cause}`);
    }
    if (asked >= 0 && t - asked > 0.5) {
      out.refusals++;
      note('jump press without an answer');
      asked = -1;
    }
    const p = player.position;
    const v = player.velocity;
    const speed = Math.hypot(v.x, v.y, v.z);
    if (speed > 4) out.fast++;
    out.metres += distH(p, last);
    last = p;
    slow = speed < 1.5 ? slow + DT : 0;
    if (Math.abs(slow - 0.6) < DT / 2) note(`hesitates in ${player.verb}`);
    if (Math.hypot(p.x - mark.at.x, p.y - mark.at.y, p.z - mark.at.z) > 0.4) {
      endStuck();
      mark = { at: p, t };
    }
    if (each && tick % 2 === 0) each(player.snapshot());
    if (player.dead) {
      note('dead');
      out.seconds = t;
      break;
    }
  }
  endStuck();
  out.gained = (out.gained + bot.done) / out.seconds;
  out.fast /= out.seconds / DT;
  out.usPerTick = (spent * 1000) / (out.seconds / DT);
  return out;
}
